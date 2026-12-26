"""Cut the small image windows in tests/windows out of the real scenes. Needs the network.

Run by hand: uv run python tests/make_windows.py
"""

import json
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from pathlib import Path

import rasterio
from pystac import Item
from rasterio.warp import transform_bounds
from rasterio.windows import from_bounds

from skywitness.imagery.search import group_passes, search_items

FOLDER = Path(__file__).parent / "windows"
# About 2.5 km across, on the edge of the Paüls scar, where tiles 31TBF and 30TYL overlap.
BBOX = (0.470, 40.865, 0.500, 40.885)
MARGIN_M = 200
DAYS = (date(2025, 6, 28), date(2025, 7, 15))
ASSETS = ("nir08", "swir22", "scl")
COLLECTIONS = ("sentinel-2-l2a", "sentinel-2-c1-l2a")
KEPT_PROPERTIES = (
    "datetime",
    "grid:code",
    "proj:code",
    "s2:datatake_id",
    "s2:processing_baseline",
    "s2:generation_time",
)


def cut_asset(item: Item, name: str) -> dict[str, object]:
    # Set here because worker threads do not inherit GDAL settings.
    with (
        rasterio.Env(GDAL_DISABLE_READDIR_ON_OPEN="EMPTY_DIR"),
        rasterio.open(item.assets[name].href) as source,
    ):
        west, south, east, north = transform_bounds("EPSG:4326", source.crs, *BBOX)
        window = from_bounds(
            west - MARGIN_M,
            south - MARGIN_M,
            east + MARGIN_M,
            north + MARGIN_M,
            source.transform,
        ).round()
        values = source.read(1, window=window)
        profile = {
            "driver": "GTiff",
            "dtype": source.dtypes[0],
            "count": 1,
            "height": values.shape[0],
            "width": values.shape[1],
            "crs": source.crs,
            "transform": source.window_transform(window),
            "nodata": 0,
            "compress": "deflate",
            "predictor": 2,
        }
    path = FOLDER / f"{item.id}_{name}.tif"
    with rasterio.open(path, "w", **profile) as target:
        target.write(values, 1)
    full = item.assets[name].to_dict()
    return {
        "href": path.name,
        "type": full["type"],
        "roles": full["roles"],
        "raster:bands": full["raster:bands"],
        "proj:shape": list(values.shape),
        "proj:transform": list(profile["transform"])[:6],
    }


def write_item(item: Item, assets: dict[str, dict[str, object]]) -> None:
    small = {
        "type": "Feature",
        "stac_version": "1.1.0",
        "stac_extensions": item.stac_extensions,
        "id": item.id,
        "collection": item.collection_id,
        "geometry": item.geometry,
        "bbox": item.bbox,
        "properties": {key: item.properties[key] for key in KEPT_PROPERTIES},
        "links": [],
        "assets": assets,
    }
    (FOLDER / f"{item.id}.json").write_text(json.dumps(small, indent=1) + "\n")


def main() -> None:
    items = [
        item
        for collection in COLLECTIONS
        for day in DAYS
        for group in group_passes(search_items(collection, BBOX, day, day))
        for item in group
    ]
    with ThreadPoolExecutor(12) as pool:
        cuts = [{name: pool.submit(cut_asset, item, name) for name in ASSETS} for item in items]
    for item, assets in zip(items, cuts, strict=True):
        write_item(item, {name: future.result() for name, future in assets.items()})
    print(*sorted(item.id for item in items), sep="\n")


if __name__ == "__main__":
    main()
