"""Run the example checks for real, and save them as files for the demo website.

uv run python web/export.py            all examples
uv run python web/export.py pauls      only this one

It needs the model server and the network, but no database. The website then only replays the files.
Use development events and published claims only, never a test event.
"""

import json
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any

import numpy as np
from odc.geo.geobox import GeoBox
from odc.geo.geom import box
from rasterio.crs import CRS
from rasterio.io import MemoryFile
from rasterio.warp import Resampling, reproject, transform
from rasterio.windows import Window as Cut

from skywitness import pipeline
from skywitness.card import card
from skywitness.graph import unsaved_checks
from skywitness.imagery.window import Window, make_grid, read_window
from skywitness.measure import forest, water, wildfire
from skywitness.pipeline import Images

HERE = Path(__file__).parent
WEB_MAP = "EPSG:3857"  # what the map draws in, so the pictures lie exactly on it
LONGEST_SIDE_PX = 2600
COLOURS = ("red", "green", "blue")
MASK_RGB = (214, 0, 110)  # --measured in styles.css
INSIDE, EDGE = 110, 255  # how opaque the measured area is

Record = dict[str, Any]


@dataclass(frozen=True)
class Example:
    text: str
    label: str
    marked: str  # the part of the text that is measured
    origin: str
    source: str | None = None  # a link to the published claim
    box: tuple[float, float, float, float] | None = None  # marked by hand if no place was found


WRITTEN = "We wrote this claim for the demo."
EXAMPLES = {
    "pauls": Example(
        "The fire near Paüls burned 5,000 hectares in July 2025.",
        "Fire, Spain",
        "5,000 hectares",
        WRITTEN,
    ),
    "al-massira": Example(
        "Between June 2022 and June 2024, Barrage Al Massira in Morocco shrank by roughly "
        "1,600 hectares.",
        "Lake, Morocco",
        "1,600 hectares",
        WRITTEN,
    ),
    "attabad": Example(
        "Attabad Lake in Hunza, Pakistan, has dried up, June 2026.",
        "Lake, Pakistan",
        "dried up",
        "Videos on X, Facebook and Instagram said this in June 2026.",
        "https://tribune.com.pk/story/2611643/fact-check-has-hunzas-attabad-lake-dried-into-a-"
        "desert-its-not-that-simple",
    ),
    "stimagka": Example(
        "A wildfire near Stimagka, Greece, burned about 540 hectares in July 2024.",
        "Fire, Greece",
        "540 hectares",
        WRITTEN,
        box=(22.6299, 37.8461, 22.7283, 37.9085),
    ),
    "arauco": Example(
        "Between 2020 and 2023, about 30,000 hectares of forest disappeared around Arauco, Chile.",
        "Forest, Chile",
        "30,000 hectares",
        WRITTEN,
    ),
    "keratea": Example(
        "In August 2025, a wildfire destroyed 1,600 hectares around Keratea, Greece.",
        "Fire near Athens",
        "1,600 hectares",
        WRITTEN,
    ),
}


@contextmanager
def kept_images() -> Iterator[list[tuple[Images, np.ndarray | None]]]:
    """All that is measured, so that the pictures show the same images and the same fire."""
    kept: list[tuple[Images, np.ndarray | None]] = []
    measure_change = pipeline.measure_change

    def keep(
        claim: Record, images: Images, method: wildfire.Method, part: np.ndarray | None = None
    ) -> tuple[Record, np.ndarray | None]:
        kept.append((images, part))
        return measure_change(claim, images, method, part)

    pipeline.measure_change = keep
    try:
        yield kept
    finally:
        pipeline.measure_change = measure_change


def measured_pixels(claim: Record, images: Images, part: np.ndarray | None = None) -> np.ndarray:
    """The same pixels that the measurement counted."""
    before, after = images.before, images.after
    seen = before.clear & after.clear
    if claim["type"] == "wildfire":
        _, patch = wildfire.measure_largest_fire(before, after, pipeline.PIXEL_HA, part=part)
        if patch is None:
            return np.zeros(seen.shape, dtype=bool)
        fall = wildfire.index_fall(before, after, wildfire.METHOD)
        return patch & seen & ~before.water & (fall >= wildfire.METHOD.burnt)
    if claim["type"] == "forest_loss":
        assert images.tree_cover is not None
        windows = [before, *(window for _, window in images.between), after]
        return seen & forest.lost_pixels(windows, images.tree_cover, forest.METHOD.lost)
    was, now = (
        (water.water_index(window) > water.WATER_MNDWI) | window.water for window in (before, after)
    )
    return seen & was & ~now


def web_grid(bbox: tuple[float, float, float, float]) -> GeoBox:
    shape = box(*bbox, "EPSG:4326").to_crs(WEB_MAP)
    left, bottom, right, top = shape.boundingbox
    return GeoBox.from_geopolygon(shape, max(right - left, top - bottom) / LONGEST_SIDE_PX)


def as_file(layers: np.ndarray, driver: str, **options: Any) -> bytes:
    count, height, width = layers.shape
    with MemoryFile() as memory:
        with memory.open(
            driver=driver, width=width, height=height, count=count, dtype="uint8", **options
        ) as image:
            image.write(layers)
        return memory.read()


def brightest(windows: list[Window]) -> float:
    """One value for both pictures, so that a difference between them is a real one."""
    values = [w.bands[c][w.clear & np.isfinite(w.bands[c])] for w in windows for c in COLOURS]
    return float(np.clip(np.percentile(np.concatenate(values), 99.5), 0.12, 0.45))


def photo(window: Window, white: float) -> bytes:
    """Natural colours, with the dark tones lifted as a camera would."""
    layers = np.stack([np.nan_to_num(window.bands[colour]) for colour in COLOURS])
    pixels = 255 * np.clip(layers / white, 0, 1) ** (1 / 1.5)
    return as_file(pixels.astype("uint8"), "WEBP", QUALITY=72)


def thumbnail(photo: bytes, area: list[float], bbox: tuple[float, float, float, float]) -> bytes:
    """A small cut-out of the changed area, for the list of checks."""
    west, south, east, north = bbox
    with MemoryFile(photo) as memory, memory.open() as image:
        across, down = image.width / (east - west), image.height / (north - south)
        x, y = ((area[0] + area[2]) / 2 - west) * across, (north - (area[1] + area[3]) / 2) * down
        wide = min(image.width, max(400.0, 1.3 * (area[2] - area[0]) * across))
        tall = min(image.height, wide / 2)
        left = min(max(0.0, x - wide / 2), image.width - wide)
        top = min(max(0.0, y - tall / 2), image.height - tall)
        size = (3, round(360 * tall / wide), 360)
        cut = image.read(
            window=Cut.from_slices((top, top + tall), (left, left + wide)),
            out_shape=size,
            resampling=Resampling.average,
        )
    return as_file(cut, "WEBP", QUALITY=75)


def overlay(pixels: np.ndarray, grid: GeoBox, onto: GeoBox) -> bytes:
    """The measured area as a coloured picture with clear edges, see-through elsewhere."""
    area = np.zeros(onto.shape, dtype="uint8")
    reproject(
        pixels.astype("uint8"),
        area,
        src_transform=grid.transform,
        src_crs=CRS.from_user_input(str(grid.crs)),
        dst_transform=onto.transform,
        dst_crs=CRS.from_user_input(WEB_MAP),
        resampling=Resampling.nearest,
    )
    inside = area.astype(bool)
    core = inside.copy()
    for axis in (0, 1):
        for step in (-1, 1):
            core &= np.roll(inside, step, axis)
    alpha = np.where(core, INSIDE, np.where(inside, EDGE, 0))
    colour = [np.full(area.shape, value) for value in MASK_RGB]
    return as_file(np.stack([*colour, alpha]).astype("uint8"), "PNG", ZLEVEL=9)


def middle_and_extent(pixels: np.ndarray, grid: GeoBox) -> tuple[list[float], list[float]]:
    """In degrees: the middle of the measured area, and its west, south, east and north end.

    The outer 2% on each side are left out, so that a few single pixels do not zoom the map out.
    """
    rows, columns = np.nonzero(pixels)
    (left, right), (top, bottom) = (np.percentile(v, (2, 98)) for v in (columns, rows))
    spots = [(columns.mean(), rows.mean()), (left, bottom), (right, top)]
    corners = [grid.transform * (float(x) + 0.5, float(y) + 0.5) for x, y in spots]
    xs, ys = ([float(c[i]) for c in corners] for i in (0, 1))
    lon, lat = transform(CRS.from_user_input(str(grid.crs)), "EPSG:4326", xs, ys)[:2]
    lon, lat = ([round(v, 5) for v in values] for values in (lon, lat))
    return [lon[0], lat[0]], [lon[1], lat[1], lon[2], lat[2]]


def export(slug: str) -> None:
    example = EXAMPLES[slug]
    checks = unsaved_checks()
    check = checks.start(example.text)
    with kept_images() as kept:
        if check["status"] == "waiting":
            answer = {"bbox": example.box} if example.box else {"place": 0}
            check = checks.confirm(check["id"], answer)
    assert check["status"] == "done", check
    saved: Record = {
        "slug": slug,
        "label": example.label,
        "text": example.text,
        "marked": example.marked,
        "origin": example.origin,
        "source": example.source,
        "checked_on": date.today().isoformat(),
        "result": check["result"],
        "claim": check.get("claim"),
        "place": check.get("place"),
        "card": None,
        "pictures": None,
    }
    if measurement := check.get("measurement"):
        claim = check["claim"]
        used = measurement["after"]["ids"], measurement["bbox"]
        images, part = next(
            k for k in kept if ([i.id for i in k[0].after_items], list(k[0].bbox)) == used
        )
        pixels = measured_pixels(claim, images, part)
        grid = make_grid(images.bbox, pipeline.RESOLUTION_M)
        onto = web_grid(images.bbox)
        colour = [read_window(i, COLOURS, onto) for i in (images.before_items, images.after_items)]
        white = brightest(colour)
        files = {
            "before.webp": photo(colour[0], white),
            "after.webp": photo(colour[1], white),
            "measured.png": overlay(pixels, grid, onto),
        }
        middle, extent = middle_and_extent(pixels, grid)
        files["small.webp"] = thumbnail(files["after.webp"], extent, images.bbox)
        folder = HERE / "public" / "checks" / slug
        folder.mkdir(parents=True, exist_ok=True)
        for name, content in files.items():
            (folder / name).write_bytes(content)
        west, south, east, north = onto.footprint("EPSG:4326").boundingbox
        saved["size"] = {name: measurement[name] for name in ("unit", "best", "low", "high")}
        saved["card"] = card(check)
        saved["pictures"] = {
            "corners": [[west, north], [east, north], [east, south], [west, south]],
            "size_px": [onto.shape[1], onto.shape[0]],
            "drawn_ha": round(float(pixels.sum()) * pipeline.PIXEL_HA, 1),
            "middle": middle,
            "area": extent,
        }
    (HERE / "src" / "checks" / f"{slug}.json").write_text(
        json.dumps(saved, indent=1, ensure_ascii=False) + "\n"
    )
    shown = saved["pictures"] and saved["pictures"]["drawn_ha"]
    print(slug, check["result"]["outcome"], check["result"]["reason"], f"drawn {shown} ha")
    # Nobody confirms the place here, so look at it: other places can have the same name.
    print("  at", check["place"]["name"] if "place" in check else "no place")


if __name__ == "__main__":
    for name in sys.argv[1:] or EXAMPLES:
        export(name)
