"""Read the Hansen Global Forest Change map. Decides what counts as forest, never what was lost."""

import math
from itertools import product

import numpy as np
import rasterio
from odc.geo.geobox import GeoBox
from rasterio.enums import Resampling
from rasterio.transform import from_bounds as from_bounds_transform
from rasterio.warp import reproject
from rasterio.windows import from_bounds

from skywitness.claims.places import widen
from skywitness.imagery.search import Bbox
from skywitness.imagery.window import GIVE_UP

VERSION = "GFC-2025-v1.13"
URL = (
    f"/vsicurl/https://storage.googleapis.com/earthenginepartners-hansen/{VERSION}/Hansen_{VERSION}"
)
TILE_DEG = 10
PIXEL_DEG = 0.00025
# Share of the ground under tree crowns in percent. 30 is the usual limit for this map.
FOREST_COVER = 30


def tile_name(lon: float, lat: float) -> str:
    """The tile is named after its upper left corner."""
    west = math.floor(lon / TILE_DEG) * TILE_DEG
    north = math.ceil(lat / TILE_DEG) * TILE_DEG
    return f"{abs(north):02}{'S' if north < 0 else 'N'}_{abs(west):03}{'W' if west < 0 else 'E'}"


def tiles(bbox: Bbox) -> list[tuple[str, Bbox]]:
    """Each tile that the box touches, with the part of the box inside it."""
    west, south, east, north = bbox
    first, last = math.floor(west / TILE_DEG), math.ceil(east / TILE_DEG)
    lowest, highest = math.floor(south / TILE_DEG), math.ceil(north / TILE_DEG)
    parts = []
    for column, row in product(range(first, last), range(highest, lowest, -1)):
        left, top = column * TILE_DEG, row * TILE_DEG
        right, bottom = left + TILE_DEG, top - TILE_DEG
        inside = (max(west, left), max(south, bottom), min(east, right), min(north, top))
        parts.append((tile_name(left, top), inside))
    return parts


def _read(layer: str, tile: str, part: Bbox) -> np.ndarray:
    with (
        rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR", **GIVE_UP),
        rasterio.open(f"{URL}_{layer}_{tile}.tif") as file,
    ):
        window = from_bounds(*part, file.transform).round_offsets().round_lengths()
        return file.read(1, window=window)


def read_box(layer: str, bbox: Bbox) -> np.ndarray:
    """All pixels of a box, for counting. If it crosses tiles, the parts follow each other."""
    return np.concatenate([_read(layer, tile, part).ravel() for tile, part in tiles(bbox)])


def read_grid(layer: str, bbox: Bbox, grid: GeoBox) -> np.ndarray:
    """The map on the grid of the images. Zero where the map has nothing."""
    result = np.zeros(grid.shape, dtype=np.uint8)
    # The grid is straight in metres, so its corners stick out of the box in degrees.
    west, south, east, north = widen(bbox, 1.0)
    for tile, part in tiles((west, south, east, north)):
        values = _read(layer, tile, part)
        found = np.zeros(grid.shape, dtype=np.uint8)
        reproject(
            values,
            found,
            src_transform=from_bounds_transform(*part, values.shape[1], values.shape[0]),
            src_crs="EPSG:4326",
            dst_transform=grid.transform,
            dst_crs=str(grid.crs),
            resampling=Resampling.nearest,
        )
        result = np.maximum(result, found)
    return result
