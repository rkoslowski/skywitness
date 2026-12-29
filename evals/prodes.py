"""Check the forest measurement against PRODES, Brazil's official map of clearings.

Run by hand: uv run python -m evals.prodes    about 3 minutes, needs the network
PRODES is independent of Hansen, whose tree cover decides what counts as forest in our measurement.
Its year runs from August to July, like our images there. It only maps clearings in old forest, so
its total says nothing about ours. The question is how much of each clearing we find.
"""

import json
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any

import numpy as np
from rasterio.features import rasterize
from rasterio.warp import transform_geom

from evals.images import DATA
from skywitness.imagery.forest_map import FOREST_COVER, read_grid
from skywitness.imagery.window import Window, make_grid
from skywitness.measure.forest import METHOD, lost_pixels
from skywitness.pipeline import RESOLUTION_M, find_images, searched_box

URL = "https://terrabrasilis.dpi.inpe.br/geoserver/prodes-legal-amz/ows"
CLAIM = {"type": "forest_loss", "start": "2021-01-01", "end": "2022-12-31"}
# From our image of about 1 August 2020 to the one of 2023.
PRODES_YEARS = (2021, 2022, 2023)
HANSEN_YEARS = (20, 21, 22, 23)
MIN_CLEARED_HA = 50

Json = dict[str, Any]


def clearings(bbox: tuple[float, ...]) -> list[Json]:
    fields = {
        "service": "WFS",
        "version": "2.0.0",
        "request": "GetFeature",
        "typeNames": "prodes-legal-amz:yearly_deforestation",
        "outputFormat": "application/json",
        "srsName": "EPSG:4674",
        "bbox": ",".join(f"{v:.5f}" for v in bbox) + ",EPSG:4674",
    }
    with urllib.request.urlopen(f"{URL}?{urllib.parse.urlencode(fields)}", timeout=60) as answer:
        found = json.load(answer)["features"]
    return [f for f in found if int(f["properties"]["year"]) in PRODES_YEARS]


def compare(place: Json) -> Json:
    box = searched_box({"kind": "place", "bbox": place["bbox"]}, "forest_loss")
    grid = make_grid(box, RESOLUTION_M)
    images = find_images(CLAIM, {"kind": "place", "bbox": place["bbox"]})
    windows: list[Window] = [images.before, *(w for _, w in images.between), images.after]
    assert images.tree_cover is not None
    found = lost_pixels(windows, images.tree_cover, METHOD.lost)
    shapes = [transform_geom("EPSG:4674", str(grid.crs), f["geometry"]) for f in clearings(box)]
    drawn = np.zeros(grid.shape, dtype=np.uint8)
    if shapes:
        rasterize(shapes, out=drawn, transform=grid.transform)
    cleared = drawn > 0
    cleared &= images.before.clear & images.after.clear & (images.tree_cover >= FOREST_COVER)
    hansen = np.isin(read_grid("lossyear", box, grid), HANSEN_YEARS)
    return {
        "name": place["name"],
        "cleared_ha": float(cleared.sum() * RESOLUTION_M**2 / 10_000),
        "ours": float(found[cleared].mean()) if cleared.any() else 0.0,
        "hansen": float(hansen[cleared].mean()) if cleared.any() else 0.0,
    }


def main() -> None:
    forests = json.loads((DATA / "forests.json").read_text())
    amazon = [
        p
        for p in forests
        if p["split"] == "dev" and p["country"] == "Brazil" and p["bbox"][1] > -15
    ]
    with ThreadPoolExecutor(3) as pool:
        rows = list(pool.map(compare, amazon))
    print(f"PRODES clearings of {date.today()}, years {PRODES_YEARS}\n")
    print("| Place | Cleared, ha | Found by us | Found by Hansen |\n|---|---|---|---|")
    used = [r for r in rows if r["cleared_ha"] >= MIN_CLEARED_HA]
    for r in used:
        print(f"| {r['name']} | {r['cleared_ha']:,.0f} | {r['ours']:.0%} | {r['hansen']:.0%} |")
    total = sum(r["cleared_ha"] for r in used)
    for name in ("ours", "hansen"):
        print(f"- {name}: {sum(r[name] * r['cleared_ha'] for r in used) / total:.0%} of the area")


if __name__ == "__main__":
    main()
