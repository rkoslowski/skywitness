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
from rasterio.features import geometry_mask
from rasterio.warp import reproject, transform_geom

from skywitness import llm, progress
from skywitness.claims.checkability import (
    LAKE_KINDS,
    check_claim_and_place,
    is_only_a_part,
    lasted_days,
)
from skywitness.claims.numbers import detect_language
from skywitness.claims.parse import ParsedClaim, parse_claim
from skywitness.claims.places import MAX_PLACE_KM, Place, PlaceUnclear, outline, widen
from skywitness.claims.scope import (
    ARCHIVE_START,
    Stop,
    check_blame,
    check_claim,
    check_text,
    first_day,
    names_a_span,
    names_cause,
    names_only_the_end,
)
from skywitness.claims.tips import TIPS
from skywitness.imagery import search
from skywitness.imagery.forest_map import VERSION, read_grid
from skywitness.imagery.land_cover import read_fields
from skywitness.imagery.offset import STORED_OFFSET
from skywitness.imagery.picture import save_picture
from skywitness.imagery.search import LANDSAT, SENTINEL_2, Bbox, acquired, middle
from skywitness.imagery.select import NoClearPass, closest_clear_pass, mosaic, nearest_clear_pass
from skywitness.imagery.webmap import map_folder, save_mask
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, make_grid
from skywitness.measure import forest, water, wildfire
from skywitness.measure.patch import in_patches
from skywitness.verdict.explain import explain, is_cut_off
from skywitness.verdict.rules import (
    MIN_CHANGE_HA,
    MIN_FOREST_SHARE,
    Measured,
    Verdict,
    decide,
    forest_lost,
    only_what_was_checked,
    ranges_agree,
)
from skywitness.version import code_version

Record = dict[str, Any]

RESOLUTION_M = 20
PIXEL_HA = RESOLUTION_M**2 / 10_000
REGION_RESOLUTION_M = 100  # a region has too many pixels for more
IMAGES_AT_ONCE = 4

HA_PER_UNIT = {"ha": 1.0, "km2": 100.0, "m2": 0.0001, "acre": 0.404686}
# "Dried up" means that at least this much of the water is gone. SPEC section 5.
DRIED_UP_PERCENT = 80.0
_DRIED_UP = re.compile(r"\b(?:dried (?:up|out)|completely dry|ran dry|run dry)\b", re.IGNORECASE)

# A fire near a village or a lake rarely starts in it. A lake is where its name says.
FIRE_MARGIN_KM = 10.0
WIDER_MARGIN_KM = 20.0  # only for a fire that reaches the edge of the first search, ADR 0026
LAKE_MARGIN_KM = 0.5
WIDER_LAKE_MARGIN_KM = 10.0  # only for a lake that goes on outside its outline, ADR 0034

# An open verdict for one of these may be settled by a newer image. Forest already uses many.
LOOK_AGAIN_TYPES = ("wildfire", "water_loss")
LOOK_AGAIN_REASONS = ("uncertain_measurement", "other_fires_nearby", "cloud_cover")

# A lake claim about less than this is about the change inside its period, if it says so. ADR 0031.
SHORT_DAYS = 330
# The two images of a short change must be at least this share of its period apart.
MIN_PERIOD_SHARE = 0.5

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
    end = min(claim.end or today, today)
    short = claim.start is None or (end - claim.start).days < SHORT_DAYS
    return calls | {
        "claim": {
            "type": claim.type,
            "place": claim.place,
            "start": claim.start and claim.start.isoformat(),  # None: the user is asked
            "end": end.isoformat(),
            "claimed": size[0],
            "claimed_unit": size[1],
            "comparison": claim.comparison,
            "dried_up": size == (None, "percent"),
            "lasted_days": lasted_days(text),
            "names_cause": names_cause(text),
            "within": claim.type == "water_loss" and short and names_a_span(text),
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
    if start < (archive := first_day(claim["type"])) or end > today:
        raise ValueError(f"The dates must lie between {archive} and today.")
    dates = {
        "start": start.isoformat(),
        "end": end.isoformat(),
        "start_given": claim["start"] is None,
        "within": claim.get("within", False) and (end - start).days < SHORT_DAYS,
    }
    return {"place": place | {"bbox": list(place["bbox"])}, "claim": claim | dates}


def is_region(place: Record) -> bool:
    """Whether all fires in it are added up, inside its border. Only fires offer such a place."""
    west, south, east, north = place["bbox"]
    return Place("", (west, south, east, north), "", "").size_km > MAX_PLACE_KM


def searched_box(place: Record, change: str) -> Bbox:
    """The place and its surroundings. `change` is the type of the claim."""
    west, south, east, north = place["bbox"]
    if is_region(place):
        return west, south, east, north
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
    days = [acquired(item).date().isoformat() for item in items]
    return {
        "day": days[0],
        # Only a whole region is put together from several days.
        **({"days": sorted(set(days))} if len(set(days)) > 1 else {}),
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
    # Only for fires: farm fields, and for a whole region the pixels inside its border.
    fields: np.ndarray | None = None
    inside: np.ndarray | None = None
    collection: str = SENTINEL_2
    # Only for lakes: whether the box follows an outline from the map, which may be too small, and
    # in a wider box the pixels of the lake that is meant.
    outlined: bool = False
    meant: np.ndarray | None = None

    @property
    def resolution_m(self) -> int:
        return search.RESOLUTION_M[self.collection] if self.inside is None else REGION_RESOLUTION_M

    @property
    def pixel_ha(self) -> float:
        return self.resolution_m**2 / 10_000


def source_for(claim: Record) -> str:
    """The satellites for both images. Two different ones would see the same ground differently."""
    start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
    first = start - timedelta(days=1)
    if claim["type"] == "water_loss" and not claim.get("within"):
        first = water.comparison_days(start, end)[0]
    return LANDSAT if first < ARCHIVE_START and claim["type"] != "forest_loss" else SENTINEL_2


def period_seen(claim: Record, images: Images) -> float:
    """The share of the claimed period that lies between the two images."""
    start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
    first, last = (acquired(i[0]).date() for i in (images.before_items, images.after_items))
    return min(1.0, (last - first).days / max(1, (end - start).days))


def inside_border(place: Record, grid: GeoBox) -> np.ndarray:
    border = transform_geom("EPSG:4326", str(grid.crs), outline(place["source"]))
    return geometry_mask([border], grid.shape, grid.transform, invert=True)


def find_images(claim: Record, place: Record) -> Images:
    """The last clear images before the change and the first ones after it."""
    bbox = searched_box(place, claim["type"])
    source = source_for(claim)
    grid = make_grid(bbox, search.RESOLUTION_M[source])
    bands = PICTURE_BANDS[claim["type"]]
    start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
    if claim["type"] == "wildfire":
        find, inside = nearest_clear_pass, None
        if is_region(place):
            grid = make_grid(bbox, REGION_RESOLUTION_M)
            find, inside = mosaic, inside_border(place, grid)
        before = find(source, bbox, grid, bands, start - timedelta(days=1), -1)
        after = find(source, bbox, grid, bands, end, 1)
        fields = read_fields(bbox, grid)
        return Images(bbox, bands, *before, *after, fields=fields, inside=inside, collection=source)
    if claim.get("within"):
        before = nearest_clear_pass(source, bbox, grid, bands, start, 1)
        after = nearest_clear_pass(source, bbox, grid, bands, end, -1)
        outlined = place["kind"] in LAKE_KINDS
        images = Images(bbox, bands, *before, *after, collection=source, outlined=outlined)
        if period_seen(claim, images) < MIN_PERIOD_SHARE:
            raise NoClearPass(start, end, hidden=True)
        return images
    if claim["type"] == "water_loss":
        days = water.comparison_days(start, end)
        before, after = (closest_clear_pass(source, bbox, grid, bands, day) for day in days)
        outlined = place["kind"] in LAKE_KINDS
        return Images(bbox, bands, *before, *after, collection=source, outlined=outlined)

    def read(day: date, bands: tuple[str, ...]) -> tuple[list[Item], Window] | NoClearPass:
        try:
            return closest_clear_pass(source, bbox, grid, bands, day)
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

    `part` holds pixels of the fire that is meant. For a lake, there is only a patch if the lake
    goes on outside its outline, because otherwise all water in the window counts.
    """
    fire = claim["type"] == "wildfire"
    before, after = images.before, images.after
    unit, patch = "ha", None
    if fire and images.inside is not None:
        assert images.fields is not None
        burnt, patch = wildfire.measure_all_fires(
            before, after, images.pixel_ha, images.fields, images.inside, method
        )
        best, low, high = burnt.area_ha, burnt.low_ha, burnt.high_ha
        visible_share = burnt.visible_share
        details: Record = {"method": asdict(method), "whole_region": True}
    elif fire:
        burnt, patch = wildfire.measure_largest_fire(
            before, after, images.pixel_ha, method, part, images.fields
        )
        best, low, high = burnt.area_ha, burnt.low_ha, burnt.high_ha
        visible_share = burnt.visible_share
        details = {"method": asdict(method), "cut_off": burnt.cut_off}
        details["others_ha"] = round(burnt.others_ha, 2)
        details["others_high_ha"] = round(burnt.others_high_ha, 2)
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
        lake = water.lake_area(before, after, images.meant)
        cut_off = (
            images.outlined and lake is not None and water.goes_on_outside(before, after, lake)
        )
        only = lake if images.meant is not None else None
        patch = lake if cut_off else only
        lost = water.measure_water_loss(before, after, images.pixel_ha, only)
        best, low, high = lost.loss_ha, lost.low_ha, lost.high_ha
        if claim["claimed_unit"] == "percent":
            unit = "percent"
            best, low, high = lost.loss_percent, lost.low_percent, lost.high_percent
        if claim.get("within"):  # the part of the period without images may hold more of the loss
            high /= period_seen(claim, images)
            high = min(100.0, high) if unit == "percent" else high
        visible_share = lost.visible_share
        details = {
            "method": {"name": "NDWI", "water": water.WATER_NDWI},
            "water": {k: round(v, 2) for k, v in asdict(lost).items()},
            "cut_off": cut_off,
        }
    return (
        {
            "bbox": list(images.bbox),
            "collection": images.collection,
            "stored_offset": STORED_OFFSET.get(images.collection),
            "resolution_m": images.resolution_m,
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
    """`measure_change`, but a fire or lake that reaches the edge is followed further out, once.

    Also returns the images that were used. The first result stays if clouds hide the wider area.
    """
    first = measure_change(claim, images, method)
    lake = claim["type"] == "water_loss"
    west, south, east, north = place["bbox"]
    bbox = widen((west, south, east, north), WIDER_LAKE_MARGIN_KM if lake else WIDER_MARGIN_KM)
    if not is_cut_off(first[0]) or first[1] is None or images.bbox == bbox:
        return images, *first
    if lake:
        return follow_lake(claim, images, bbox, first[1]) or (images, first[0], None)
    grid = make_grid(bbox, images.resolution_m)
    source = images.collection
    # From the days that were clear enough the first time, not from the days of the claim.
    before, after = (acquired(i[0]).date() for i in (images.before_items, images.after_items))
    try:
        wider = Images(
            bbox,
            images.bands,
            *nearest_clear_pass(source, bbox, grid, images.bands, before, -1),
            *nearest_clear_pass(source, bbox, grid, images.bands, after, 1),
            fields=read_fields(bbox, grid),
            collection=source,
        )
    except NoClearPass:
        return images, *first
    part = moved(first[1], make_grid(images.bbox, images.resolution_m), grid)
    found, patch = measure_change(claim, wider, method, part)
    if patch is None or found["visible_share"] < MIN_VISIBLE_SHARE:
        return images, *first
    return wider, found, patch


def follow_lake(
    claim: Record, images: Images, bbox: Bbox, lake: np.ndarray
) -> tuple[Images, Record, np.ndarray | None] | None:
    """Measure the whole lake, without other lakes nearby. None if clouds hide the wider area."""
    grid, source = make_grid(bbox, images.resolution_m), images.collection
    before, after = (acquired(i[0]).date() for i in (images.before_items, images.after_items))
    try:
        if claim.get("within"):  # both images must stay inside the period
            first = nearest_clear_pass(source, bbox, grid, images.bands, before, 1)
            last = nearest_clear_pass(source, bbox, grid, images.bands, after, -1)
        else:
            first, last = (
                closest_clear_pass(source, bbox, grid, images.bands, day) for day in (before, after)
            )
        meant = moved(lake, make_grid(images.bbox, images.resolution_m), grid)
        wider = replace(
            images,
            **{"bbox": bbox, "before_items": first[0], "before": first[1]},
            **{"after_items": last[0], "after": last[1], "meant": meant},
        )
        found, patch = measure_change(claim, wider)
    except NoClearPass:
        return None
    too_short = claim.get("within") and period_seen(claim, wider) < MIN_PERIOD_SHARE
    if patch is None or found["visible_share"] < MIN_VISIBLE_SHARE or too_short:
        return None
    return wider, found, patch


def no_image(error: NoClearPass) -> Record:
    reason = "cloud_cover" if error.hidden else "no_scenes"
    return _stop(Stop("cannot_tell", reason, str(error)))


def may_look_again(claim: Record, first: Record) -> bool:
    if claim["type"] not in LOOK_AGAIN_TYPES or claim.get("within") or "whole_region" in first:
        return False
    return judge(claim, add_other_fires(claim, first))["verdict"]["reason"] in LOOK_AGAIN_REASONS


def newer_image(images: Images) -> Images:
    """The same comparison with the next clear image from after the change."""
    day = acquired(images.after_items[0]).date() + timedelta(days=1)
    grid = make_grid(images.bbox, images.resolution_m)
    items, window = nearest_clear_pass(images.collection, images.bbox, grid, images.bands, day, 1)
    return replace(images, after_items=items, after=window)


def add_other_fires(claim: Record, found: Record) -> Record:
    """Also count the other burnt patches if the claim is larger than the largest one. ADR 0032.

    The low end stays that of the largest fire, because the claim may mean only that one.
    """
    others_ha, claimed = found.get("others_ha", 0.0), claim["claimed"]
    if not others_ha or claimed is None or claimed <= found["best"]:
        return found
    if judge(claim, found)["verdict"]["outcome"] == "supported":
        return found
    return found | {
        "best": round(found["best"] + others_ha, 2),
        "high": round(found["high"] + found["others_high_ha"], 2),
        "largest_ha": found["best"],
        "largest_high_ha": found["high"],
    }


def choose(claim: Record, first: Record, second: Record) -> Record:
    """The second measurement if it settles the claim and agrees with the first. ADR 0019."""
    settled = judge(claim, add_other_fires(claim, second))["verdict"]["outcome"] != "cannot_tell"
    if not settled or not ranges_agree(_measured(claim, first), _measured(claim, second)):
        return first
    look = {name: first[name] for name in ("after", "best", "low", "high", "visible_share")}
    return second | {"first_look": look}


def drawn_pixels(
    claim: Record, images: Images, patch: np.ndarray | None, all_fires: bool = False
) -> np.ndarray:
    """The same pixels that the measurement counted, for the map. `patch` is the measured fire."""
    before, after = images.before, images.after
    seen = before.clear & after.clear
    if claim["type"] == "wildfire":
        if patch is None:
            return np.zeros_like(seen)
        if images.inside is not None:
            return patch
        fall = wildfire.index_fall(before, after, wildfire.METHOD)
        burnt = seen & ~before.water & (fall >= wildfire.METHOD.burnt)
        return in_patches(burnt, images.fields) if all_fires else patch & burnt
    if claim["type"] == "forest_loss":
        assert images.tree_cover is not None
        windows = [before, *(window for _, window in images.between), after]
        return seen & forest.lost_pixels(windows, images.tree_cover, forest.METHOD.lost)
    was, now = (water.water_index(window) > water.WATER_NDWI for window in (before, after))
    return seen & was & ~now & (True if patch is None else patch)


def measure(claim: Record, place: Record, run: str) -> Record:
    """Find images from before and after, and measure the change between them."""
    progress.tell("finding images")
    try:
        images = find_images(claim, place)
    except NoClearPass as error:
        return no_image(error)
    except PlaceUnclear as error:  # a region without a border on the map, such as a long river
        return _stop(Stop("cannot_tell", "place_unclear", str(error)))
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
    measurement = add_other_fires(claim, measurement)
    drawn = drawn_pixels(claim, images, patch, all_fires="largest_ha" in measurement)
    save_mask(drawn, map_folder(run) / "mask.npz")
    return {"measurement": measurement | {"pictures": pictures}}


def _measured(claim: Record, measurement: Record) -> Measured:
    # A share of a part is no limit for the share of the whole, `judge` looks at that.
    larger = is_cut_off(measurement) and measurement["unit"] == "ha"
    return Measured(
        measurement["best"],
        measurement["low"],
        measurement["high"],
        measurement["visible_share"],
        larger or claim.get("region", False),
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
        if verdict.reason == "uncertain_measurement" and "largest_ha" in measurement:
            alone = {"best": measurement["largest_ha"], "high": measurement["largest_high_ha"]}
            largest = _measured(claim, measurement | alone)
            if (
                decide(claim["claimed"], claim["comparison"], largest, smallest).outcome
                == "contradicted"
            ):
                verdict = Verdict("cannot_tell", "other_fires_nearby")
    # An area at one place is a lower limit for the region. A share says nothing about the rest.
    share = measurement["unit"] == "percent" and verdict.outcome != "cannot_tell"
    still_wet = claim["dried_up"] and verdict.outcome == "contradicted"
    if share and not still_wet and is_cut_off(measurement):
        verdict = Verdict("cannot_tell", "cut_off")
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
