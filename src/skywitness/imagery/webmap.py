"""Pictures of a finished check that lie exactly on a web map."""

import math
import re
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import numpy as np
import pystac_client
from odc.geo.geobox import GeoBox
from odc.geo.geom import box
from pystac import Item
from rasterio.crs import CRS
from rasterio.io import MemoryFile
from rasterio.warp import Resampling, reproject, transform
from rasterio.windows import Window as Cut

from skywitness.imagery.search import Bbox, middle, server_url
from skywitness.imagery.select import together
from skywitness.imagery.window import Window, make_grid
from skywitness.version import cache_folder

WEB_MAP = "EPSG:3857"  # what the map draws in
LONGEST_SIDE_PX = 2600
# A little coarser than 20 m, so that the smaller copies inside the colour files are read. That is
# about five times faster than the full 10 m.
QUICK_M = 20.5
COLOURS = ("red", "green", "blue")
VIEW_WHITE = 0.5  # reflectance shown as full brightness in the second view
MASK_RGB = (214, 0, 110)  # --measured in web/src/styles.css
INSIDE, EDGE = 110, 255  # how opaque the measured area is
FILES = (
    "before.webp",
    "after.webp",
    "view_before.webp",
    "view_after.webp",
    "measured.png",
    "small.webp",
)

Record = dict[str, Any]


def map_folder(run: str) -> Path:
    if not re.fullmatch(r"[0-9a-f-]{36}", run):
        raise ValueError("not a check")
    return cache_folder() / "maps" / run


def save_mask(pixels: np.ndarray, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, shape=np.array(pixels.shape), bits=np.packbits(pixels))


def load_mask(path: Path) -> np.ndarray:
    with np.load(path) as saved:
        height, width = saved["shape"]
        return np.unpackbits(saved["bits"], count=height * width).reshape(height, width) > 0


def find_items(collection: str, ids: list[str]) -> list[Item]:
    client = pystac_client.Client.open(server_url(collection))
    return list(client.search(collections=[collection], ids=ids).items())


def web_grid(bbox: Bbox, finest_m: float = 0) -> GeoBox:
    shape = box(*bbox, "EPSG:4326").to_crs(WEB_MAP)
    left, bottom, right, top = shape.boundingbox
    # A metre on the web map is shorter on the ground, the further from the equator.
    stretch = 1 / math.cos(math.radians(middle(bbox)[1]))
    pixel = max(max(right - left, top - bottom) / LONGEST_SIDE_PX, finest_m * stretch)
    return GeoBox.from_geopolygon(shape, pixel)


def _as_file(layers: np.ndarray, driver: str, **options: Any) -> bytes:
    count, height, width = layers.shape
    with MemoryFile() as memory:
        with memory.open(
            driver=driver, width=width, height=height, count=count, dtype="uint8", **options
        ) as image:
            image.write(layers)
        return memory.read()


def _brightest(windows: list[Window]) -> float:
    """One value for both pictures, so that a difference between them is a real one."""
    values = [w.bands[c][w.clear & np.isfinite(w.bands[c])] for w in windows for c in COLOURS]
    return float(np.clip(np.percentile(np.concatenate(values), 99.5), 0.12, 0.45))


def _photo(window: Window, bands: tuple[str, ...], white: float, lift: float) -> bytes:
    """Three bands as red, green and blue. `lift` above 1 brightens dark tones like a camera."""
    layers = np.stack([np.nan_to_num(window.bands[band]) for band in bands])
    pixels = 255 * np.clip(layers / white, 0, 1) ** (1 / lift)
    return _as_file(pixels.astype("uint8"), "WEBP", QUALITY=72)


def _thumbnail(photo: bytes, area: list[float], bbox: Bbox) -> bytes:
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
    return _as_file(cut, "WEBP", QUALITY=75)


def _overlay(pixels: np.ndarray, grid: GeoBox, onto: GeoBox) -> bytes:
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
    return _as_file(np.stack([*colour, alpha]).astype("uint8"), "PNG", ZLEVEL=9)


def _middle_and_extent(pixels: np.ndarray, grid: GeoBox) -> tuple[list[float], list[float]]:
    """In degrees: the middle of the measured area, and its west, south, east and north end.

    The outer 2% on each side are left out, so that a few single pixels do not zoom the map out.
    If nothing was measured, it is the whole window.
    """
    rows, columns = np.nonzero(pixels if pixels.any() else np.ones_like(pixels))
    (left, right), (top, bottom) = (np.percentile(v, (2, 98)) for v in (columns, rows))
    spots = [(columns.mean(), rows.mean()), (left, bottom), (right, top)]
    corners = [grid.transform * (float(x) + 0.5, float(y) + 0.5) for x, y in spots]
    xs, ys = ([float(c[i]) for c in corners] for i in (0, 1))
    lon, lat = transform(CRS.from_user_input(str(grid.crs)), "EPSG:4326", xs, ys)[:2]
    lon, lat = ([round(v, 5) for v in values] for values in (lon, lat))
    return [lon[0], lat[0]], [lon[1], lat[1], lon[2], lat[2]]


def make_map(
    measurement: Record,
    view: tuple[str, ...],
    pixels: np.ndarray,
    folder: Path,
    finest_m: float = QUICK_M,
) -> Record:
    """Write the pictures into `folder`, and return where they lie. Reads the images again.

    `view` are the bands of the second view, as red, green and blue.
    """
    bbox: Bbox = tuple(measurement["bbox"])
    resolution_m = measurement["resolution_m"]
    grid, onto = make_grid(bbox, resolution_m), web_grid(bbox, finest_m)
    bands = (*COLOURS, *(band for band in view if band not in COLOURS))

    def read(name: str) -> Window:
        items = find_items(measurement["collection"], measurement[name]["ids"])
        return together(items, bands, onto, -1 if name == "before" else 1)

    with ThreadPoolExecutor(2) as pool:
        before, after = pool.map(read, ("before", "after"))
    white = _brightest([before, after])
    centre, extent = _middle_and_extent(pixels, grid)
    files = {
        "before.webp": _photo(before, COLOURS, white, 1.5),
        "after.webp": _photo(after, COLOURS, white, 1.5),
        "view_before.webp": _photo(before, view, VIEW_WHITE, 1.0),
        "view_after.webp": _photo(after, view, VIEW_WHITE, 1.0),
        "measured.png": _overlay(pixels, grid, onto),
    }
    files["small.webp"] = _thumbnail(files["after.webp"], extent, bbox)
    folder.mkdir(parents=True, exist_ok=True)
    for name, content in files.items():
        (folder / name).write_bytes(content)
    west, south, east, north = onto.footprint("EPSG:4326").boundingbox
    return {
        "corners": [[west, north], [east, north], [east, south], [west, south]],
        "size_px": [onto.shape[1], onto.shape[0]],
        "drawn_ha": round(float(pixels.sum()) * resolution_m**2 / 10_000, 1),
        "middle": centre,
        "area": extent,
    }
