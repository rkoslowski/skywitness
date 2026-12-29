"""The steps of a check, as plain functions. graph.py puts them in order.

Every step takes and returns plain records, so that they can be saved and shown.
"""

import re
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict, dataclass, replace
from datetime import date, timedelta
from typing import Any

import numpy as np
from odc.geo.geobox import GeoBox
from pystac import Item
from rasterio.enums import Resampling
from rasterio.warp import reproject

from skywitness import llm, progress
from skywitness.claims.checkability import (
    LAKE_KINDS,
    check_claim_and_place,
    is_only_a_part,
    lasted_days,
)
from skywitness.claims.numbers import detect_language
from skywitness.claims.parse import ParsedClaim, parse_claim
from skywitness.claims.places import MAX_PLACE_KM, Place, widen
from skywitness.claims.scope import (
    ARCHIVE_START,
    Stop,
    check_blame,
    check_claim,
    check_text,
    names_cause,
    names_only_the_end,
)
from skywitness.claims.tips import TIPS
from skywitness.imagery.forest_map import VERSION, read_grid
from skywitness.imagery.offset import STORED_OFFSET
from skywitness.imagery.picture import save_picture
from skywitness.imagery.search import Bbox, acquired, middle
from skywitness.imagery.select import NoClearPass, closest_clear_pass, nearest_clear_pass
from skywitness.imagery.webmap import map_folder, save_mask
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, make_grid
from skywitness.measure import forest, water, wildfire
from skywitness.verdict.explain import explain, is_cut_off
from skywitness.verdict.rules import (
    MIN_CHANGE_HA,
    MIN_FOREST_SHARE,
    Measured,
    Verdict,
    decide,
    forest_lost,
    maybe_several_fires,
    only_what_was_checked,
    ranges_agree,
)
from skywitness.version import code_version

Record = dict[str, Any]

COLLECTION = "sentinel-2-l2a"
RESOLUTION_M = 20
PIXEL_HA = RESOLUTION_M**2 / 10_000
IMAGES_AT_ONCE = 4

HA_PER_UNIT = {"ha": 1.0, "km2": 100.0, "m2": 0.0001, "acre": 0.404686}
# "Dried up" means that at least this much of the water is gone. SPEC section 5.
DRIED_UP_PERCENT = 80.0
_DRIED_UP = re.compile(r"\b(?:dried (?:up|out)|completely dry|ran dry|run dry)\b", re.IGNORECASE)

# A fire near a village or a lake rarely starts in it. A lake is where its name says.
FIRE_MARGIN_KM = 10.0
WIDER_MARGIN_KM = 20.0  # only for a fire that reaches the edge of the first search, ADR 0026
LAKE_MARGIN_KM = 0.5

# An open verdict for one of these may be settled by a newer image. Forest already uses many.
LOOK_AGAIN_TYPES = ("wildfire", "water_loss")
LOOK_AGAIN_REASONS = ("uncertain_measurement", "cloud_cover")

# Shown as red, green and blue. For fires and forest, the first two are the ones that are measured.
PICTURE_BANDS = {
    "wildfire": (wildfire.SWIR, wildfire.NIR, "red"),
    "water_loss": ("swir16", water.NIR, water.GREEN),
    "forest_loss": (forest.SWIR, forest.NIR, "red"),
}


def _stop(stop: Stop) -> Record:
    return {"stop": asdict(stop)}


def _model_call(step: str, reply: llm.Reply) -> Record:
    return {"step": step, **asdict(reply)}


def claimed_size(claim: ParsedClaim, text: str) -> tuple[float | None, str] | Stop:
    """The claimed value in hectares or percent."""
    if claim.value is None:
        dried_up = claim.type == "water_loss" and _DRIED_UP.search(text)
        return (None, "percent") if dried_up else (None, "ha")
    if claim.unit in HA_PER_UNIT:
        return claim.value * HA_PER_UNIT[claim.unit], "ha"
    if claim.unit == "percent" and claim.type == "water_loss" and claim.value <= 100:
        return claim.value, "percent"
    return Stop("cannot_tell", "size_unclear", "The size in the claim has no usable unit.")


def read_claim(
    text: str,
    today: date,
    parse: Callable[[str], tuple[ParsedClaim, llm.Reply]] = parse_claim,
) -> Record:
    """Everything before the place lookup. The text itself goes no further than this."""
    if stop := check_text(text, detect_language(text)):
        return _stop(stop)
    try:
        claim, reply = parse(text)
    except ValueError:
        return _stop(Stop("cannot_tell", "claim_unclear", "The claim could not be read."))
    calls = {"model_calls": [_model_call("parse", reply)]}
    if names_only_the_end(text):
        claim = replace(claim, start=None, end=claim.end or claim.start)
    if stop := check_claim(claim, today):
        return calls | _stop(stop)
    size = claimed_size(claim, text)
    if isinstance(size, Stop):
        return calls | _stop(size)
    if stop := check_blame(text, has_size=size != (None, "ha")):
        return calls | _stop(stop)
    return calls | {
        "claim": {
            "type": claim.type,
            "place": claim.place,
            "start": claim.start and claim.start.isoformat(),  # None: the user is asked
            "end": min(claim.end or today, today).isoformat(),
            "claimed": size[0],
            "claimed_unit": size[1],
            "comparison": claim.comparison,
            "dried_up": size == (None, "percent"),
            "lasted_days": lasted_days(text),
            "names_cause": names_cause(text),
        }
    }


def read_confirmation(answer: Any, places: list[Record], claim: Record, today: date) -> Record:
    """Check what the user confirmed. Raises ValueError with a message for the user.

    `place` is a position in the list, or `bbox` is a box that the user marked.
    """
    if not isinstance(answer, dict):
        raise ValueError("The answer must name a place.")
    if (box := answer.get("bbox")) is not None:
        try:
            west, south, east, north = (float(v) for v in box)
        except (TypeError, ValueError):
            raise ValueError("The box needs west, south, east and north in degrees.") from None
        if not (-180 <= west <= east <= 180 and -80 <= south <= north <= 80):
            raise ValueError("The box must be in the order west, south, east, north.")
        chosen = Place("marked by hand", (west, south, east, north), "marked", "user")
        if chosen.size_km > MAX_PLACE_KM:
            raise ValueError(f"The box is wider than {MAX_PLACE_KM} km.")
        place = asdict(chosen)
    else:
        position = answer.get("place")
        if type(position) is not int or not 0 <= position < len(places):
            raise ValueError("Choose one of the listed places, search again, or give a box.")
        place = places[position]
    if not (answer.get("start") or claim["start"]):
        raise ValueError("The claim does not say when it began. Give the first day.")
    try:
        start, end = (date.fromisoformat(answer.get(n) or claim[n]) for n in ("start", "end"))
    except (TypeError, ValueError):
        raise ValueError("Dates must look like 2025-07-31.") from None
    if start > end:
        raise ValueError("The start is after the end.")
    if start < ARCHIVE_START or end > today:
        raise ValueError(f"The dates must lie between {ARCHIVE_START} and today.")
    dates = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "start_given": claim["start"] is None,
    }
    return {"place": place | {"bbox": list(place["bbox"])}, "claim": claim | dates}


def searched_box(place: Record, change: str) -> Bbox:
    """The place and its surroundings. `change` is the type of the claim."""
    west, south, east, north = place["bbox"]
    # A box marked by hand is the lake itself. A point does not say how large the lake is.
    outlined = place["kind"] in LAKE_KINDS or (place["kind"] == "marked" and west < east)
    margin_km = LAKE_MARGIN_KM if change == "water_loss" and outlined else FIRE_MARGIN_KM
    return widen((west, south, east, north), margin_km)


def checks_only_a_part(place: Record, named: Record, change: str) -> bool:
    """Whether the confirmed place leaves out most of the one that the claim names."""
    west, south, east, north = named["bbox"]
    if place["kind"] == "marked":  # a lake marked in its village is the lake that is meant
        place = place | {"kind": "place"}
    return is_only_a_part(searched_box(place, change), (west, south, east, north))


def gate(claim: Record, place: Record) -> Record:
    """The checkability gate: stop here if images can never settle the claim."""
    stop = check_claim_and_place(claim, place)
    return _stop(stop) if stop else {}


def _scene(items: list[Item], window: Window) -> Record:
    return {
        "day": acquired(items[0]).date().isoformat(),
        "ids": [item.id for item in items],
        "links": [link for item in items if (link := item.get_self_href())],
        "visible_share": round(window.visible_share, 4),
    }


@dataclass(frozen=True)
class Images:
    bbox: Bbox
    bands: tuple[str, ...]
    before_items: list[Item]
    before: Window
    after_items: list[Item]
    after: Window
    # Only for forest: one pass for each year in between, and the tree cover in percent.
    between: tuple[tuple[list[Item], Window], ...] = ()
    tree_cover: np.ndarray | None = None


def find_images(claim: Record, place: Record) -> Images:
    """The last clear images before the change and the first ones after it."""
    bbox = searched_box(place, claim["type"])
    grid = make_grid(bbox, RESOLUTION_M)
    bands = PICTURE_BANDS[claim["type"]]
    start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
    if claim["type"] == "wildfire":
        before = nearest_clear_pass(COLLECTION, bbox, grid, bands, start - timedelta(days=1), -1)
        after = nearest_clear_pass(COLLECTION, bbox, grid, bands, end, 1)
        return Images(bbox, bands, *before, *after)
    if claim["type"] == "water_loss":
        days = water.comparison_days(start, end)
        before, after = (closest_clear_pass(COLLECTION, bbox, grid, bands, day) for day in days)
        return Images(bbox, bands, *before, *after)

    def read(day: date, bands: tuple[str, ...]) -> tuple[list[Item], Window] | NoClearPass:
        try:
            return closest_clear_pass(COLLECTION, bbox, grid, bands, day)
        except NoClearPass as error:
            return error

    days = forest.comparison_days(start, end, middle(bbox), date.today())
    # Only the first and the last image are shown, so the others need no third colour.
    wanted = [bands, *[bands[:2]] * (len(days) - 2), bands]
    with ThreadPoolExecutor(IMAGES_AT_ONCE) as pool:
        cover = pool.submit(read_grid, "treecover2000", bbox, grid)
        before, *between, after = pool.map(read, days, wanted)
    for found in (before, after):
        if isinstance(found, NoClearPass):
            raise found
    assert not isinstance(before, NoClearPass) and not isinstance(after, NoClearPass)
    # A cloudy year in between only makes it easier to miss a clearing.
    seen = tuple(found for found in between if not isinstance(found, NoClearPass))
    return Images(bbox, bands, *before, *after, seen, cover.result())


def measure_change(
    claim: Record,
    images: Images,
    method: wildfire.Method = wildfire.METHOD,
    part: np.ndarray | None = None,
) -> tuple[Record, np.ndarray | None]:
    """The measurement, and the patch that was measured if there is one.

    `part` holds pixels of the fire that is meant.
    """
    fire = claim["type"] == "wildfire"
    before, after = images.before, images.after
    unit, patch = "ha", None
    if fire:
        burnt, patch = wildfire.measure_largest_fire(before, after, PIXEL_HA, method, part)
        best, low, high = burnt.area_ha, burnt.low_ha, burnt.high_ha
        visible_share = burnt.visible_share
        details: Record = {"method": asdict(method), "cut_off": burnt.cut_off}
        details["elsewhere_ha"] = round(burnt.elsewhere_ha, 2)
    elif claim["type"] == "forest_loss":
        assert images.tree_cover is not None
        windows = [before, *(window for _, window in images.between), after]
        gone = forest.measure_lost_forest(windows, images.tree_cover, PIXEL_HA)
        # Part of the loss can lie outside the claimed period, but still between the images.
        start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
        days = (acquired(items[0]).date() for items in (images.before_items, images.after_items))
        share = forest.period_share(start, end, *days)
        best, low, high = gone.area_ha, gone.low_ha * share, gone.high_ha
        visible_share = gone.visible_share
        details = {
            "method": asdict(forest.METHOD) | {"forest_map": VERSION},
            "forest_ha": round(gone.forest_ha, 1),
            "period_share": round(share, 2),
            "between": [_scene(items, window) for items, window in images.between],
        }
    else:
        lost = water.measure_water_loss(before, after, PIXEL_HA)
        best, low, high = lost.loss_ha, lost.low_ha, lost.high_ha
        if claim["claimed_unit"] == "percent":
            unit = "percent"
            best, low, high = lost.loss_percent, lost.low_percent, lost.high_percent
        visible_share = lost.visible_share
        details = {
            "method": {"name": "NDWI", "water": water.WATER_NDWI},
            "water": {k: round(v, 2) for k, v in asdict(lost).items()},
        }
    return (
        {
            "bbox": list(images.bbox),
            "collection": COLLECTION,
            "stored_offset": STORED_OFFSET[COLLECTION],
            "resolution_m": RESOLUTION_M,
            "before": _scene(images.before_items, before),
            "after": _scene(images.after_items, after),
            "unit": unit,
            "best": round(best, 2),
            "low": round(min(low, best), 2),
            "high": round(max(high, best), 2),
            "visible_share": round(visible_share, 4),
            **details,
            "code_version": code_version(),
        },
        patch,
    )


def moved(mask: np.ndarray, old: GeoBox, new: GeoBox) -> np.ndarray:
    """The same pixels on another grid."""
    result = np.zeros(new.shape, dtype=np.uint8)
    reproject(
        mask.astype(np.uint8),
        result,
        src_transform=old.transform,
        src_crs=str(old.crs),
        dst_transform=new.transform,
        dst_crs=str(new.crs),
        resampling=Resampling.nearest,
    )
    return result > 0


def measure_whole(
    claim: Record, place: Record, images: Images, method: wildfire.Method = wildfire.METHOD
) -> tuple[Images, Record, np.ndarray | None]:
    """`measure_change`, but a fire that reaches the edge is followed further out, once.

    Also returns the images that were used. The first result stays if clouds hide the wider area.
    """
    first = measure_change(claim, images, method)
    west, south, east, north = place["bbox"]
    bbox = widen((west, south, east, north), WIDER_MARGIN_KM)
    if not is_cut_off(first[0]) or first[1] is None or images.bbox == bbox:
        return images, *first
    grid = make_grid(bbox, RESOLUTION_M)
    # From the days that were clear enough the first time, not from the days of the claim.
    before, after = (acquired(i[0]).date() for i in (images.before_items, images.after_items))
    try:
        wider = Images(
            bbox,
            images.bands,
            *nearest_clear_pass(COLLECTION, bbox, grid, images.bands, before, -1),
            *nearest_clear_pass(COLLECTION, bbox, grid, images.bands, after, 1),
        )
    except NoClearPass:
        return images, *first
    part = moved(first[1], make_grid(images.bbox, RESOLUTION_M), grid)
    found, patch = measure_change(claim, wider, method, part)
    if patch is None or found["visible_share"] < MIN_VISIBLE_SHARE:
        return images, *first
    return wider, found, patch


def no_image(error: NoClearPass) -> Record:
    reason = "cloud_cover" if error.hidden else "no_scenes"
    return _stop(Stop("cannot_tell", reason, str(error)))


def may_look_again(claim: Record, first: Record) -> bool:
    return claim["type"] in LOOK_AGAIN_TYPES and (
        judge(claim, first)["verdict"]["reason"] in LOOK_AGAIN_REASONS
    )


def newer_image(images: Images) -> Images:
    """The same comparison with the next clear image from after the change."""
    day = acquired(images.after_items[0]).date() + timedelta(days=1)
    grid = make_grid(images.bbox, RESOLUTION_M)
    items, window = nearest_clear_pass(COLLECTION, images.bbox, grid, images.bands, day, 1)
    return replace(images, after_items=items, after=window)


def choose(claim: Record, first: Record, second: Record) -> Record:
    """The second measurement if it settles the claim and agrees with the first. ADR 0019."""
    settled = judge(claim, second)["verdict"]["outcome"] != "cannot_tell"
    if not settled or not ranges_agree(_measured(claim, first), _measured(claim, second)):
        return first
    look = {name: first[name] for name in ("after", "best", "low", "high", "visible_share")}
    return second | {"first_look": look}


def drawn_pixels(claim: Record, images: Images, patch: np.ndarray | None) -> np.ndarray:
    """The same pixels that the measurement counted, for the map. `patch` is the measured fire."""
    before, after = images.before, images.after
    seen = before.clear & after.clear
    if claim["type"] == "wildfire":
        if patch is None:
            return np.zeros_like(seen)
        fall = wildfire.index_fall(before, after, wildfire.METHOD)
        return patch & seen & ~before.water & (fall >= wildfire.METHOD.burnt)
    if claim["type"] == "forest_loss":
        assert images.tree_cover is not None
        windows = [before, *(window for _, window in images.between), after]
        return seen & forest.lost_pixels(windows, images.tree_cover, forest.METHOD.lost)
    was, now = (water.water_index(window) > water.WATER_NDWI for window in (before, after))
    return seen & was & ~now


def measure(claim: Record, place: Record, run: str) -> Record:
    """Find images from before and after, and measure the change between them."""
    progress.tell("finding images")
    try:
        images = find_images(claim, place)
    except NoClearPass as error:
        return no_image(error)
    progress.tell("measuring")
    images, measurement, patch = measure_whole(claim, place, images)
    if may_look_again(claim, measurement):
        try:
            newer = newer_image(images)
        except NoClearPass:
            newer = None
        if newer:
            newer, second, second_patch = measure_whole(claim, place, newer)
            chosen = choose(claim, measurement, second)
            if chosen is not measurement:
                images, measurement, patch = newer, chosen, second_patch
    pictures = {
        "before": save_picture(images.before, images.bands, run, "before"),
        "after": save_picture(images.after, images.bands, run, "after", patch),
    }
    save_mask(drawn_pixels(claim, images, patch), map_folder(run) / "mask.npz")
    return {"measurement": measurement | {"pictures": pictures}}


def _measured(claim: Record, measurement: Record) -> Measured:
    return Measured(
        measurement["best"],
        measurement["low"],
        measurement["high"],
        measurement["visible_share"],
        is_cut_off(measurement) or claim.get("region", False),
    )


def judge(claim: Record, measurement: Record) -> Record:
    """Apply the rules of SPEC section 6."""
    progress.tell("deciding")
    region = claim.get("region", False)
    measured = _measured(claim, measurement)
    if claim.get("type") == "forest_loss":
        smallest = max(MIN_CHANGE_HA, MIN_FOREST_SHARE * measurement["forest_ha"])
        return {"verdict": asdict(forest_lost(claim["claimed"], measured, smallest))}
    if claim["dried_up"]:
        verdict = decide(None, None, measured, DRIED_UP_PERCENT)
        if verdict.reason == "no_change_found" and measured.best > 0:
            verdict = Verdict(verdict.outcome, "exaggerated", verdict.confidence)
    else:
        smallest = MIN_CHANGE_HA
        if measurement["unit"] == "percent":
            lake_ha = measurement["water"]["before_ha"]
            smallest = min(100.0, 100 * MIN_CHANGE_HA / lake_ha) if lake_ha else 100.0
        verdict = decide(claim["claimed"], claim["comparison"], measured, smallest)
        # Missing in lakes, and in checks saved before other patches were counted.
        if elsewhere_ha := measurement.get("elsewhere_ha"):
            whole = replace(measured, high=measured.high + elsewhere_ha)
            together = decide(claim["claimed"], claim["comparison"], whole, smallest)
            verdict = maybe_several_fires(verdict, together)
    # An area at one place is a lower limit for the region. A share says nothing about the rest.
    share = measurement["unit"] == "percent" and verdict.outcome != "cannot_tell"
    if region and (share or verdict.reason == "cut_off"):
        verdict = Verdict("cannot_tell", "part_of_region")
    has_size = claim["claimed"] is not None or claim["dried_up"]
    verdict = only_what_was_checked(verdict, has_size, claim.get("names_cause", False))
    return {"verdict": asdict(verdict)}


def word(claim: Record, verdict: Record, measurement: Record) -> Record:
    explanation, reply = explain(claim, verdict, measurement)
    calls = [_model_call("explain", reply)] if reply else []
    return {"explanation": explanation, "model_calls": calls}


def outcome(state: Record) -> Record:
    """The end of a run: a verdict, or the reason why there is none, and a tip if one can help."""
    if stop := state.get("stop"):
        end = {"outcome": stop["outcome"], "reason": stop["reason"], "text": stop["message"]}
    else:
        verdict = state["verdict"]
        end = {"outcome": verdict["outcome"], "reason": verdict["reason"]}
        end["text"] = state["explanation"]["text"]
    if tip := TIPS.get(end["reason"]):
        end["tip"] = tip
    return end
