"""Make the before and after images for the vision baseline.

Run by hand: uv run python -m evals.images
The images go to a cache outside the repository. evals/data/images*_dev.json lists the scenes and a
checksum of every image, so that recorded answers can be replayed without the images.
"""

import argparse
import hashlib
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

from skywitness.imagery.picture import to_jpeg
from skywitness.imagery.search import acquired
from skywitness.imagery.select import NoClearPass, closest_clear_pass, nearest_clear_pass
from skywitness.imagery.window import make_grid
from skywitness.measure.water import comparison_days
from skywitness.pipeline import PICTURE_BANDS

DATA = Path(__file__).parent / "data"
CACHE = Path(os.environ.get("SKYWITNESS_CACHE", "~/.cache/skywitness")).expanduser() / "evals"
COLLECTION = "sentinel-2-l2a"
MAX_SIDE_PX = 768

# Shown as red, green and blue. Burnt ground is bright in the first and dark in the second.
BANDS = ("swir22", "nir08", "red")
WATER_BANDS = PICTURE_BANDS["water_loss"]  # water is dark in all three


# The part of the file names that tells the types of claim apart.
SUFFIX = {"wildfire": "", "water_loss": "_water"}
EVENTS = {"wildfire": ("fires.json", "code"), "water_loss": ("reservoirs.json", "name")}
AT_ONCE = 10


def dev_boxes(kind: str) -> dict[str, list[float]]:
    file, name = EVENTS[kind]
    events = json.loads((DATA / file).read_text())
    return {e[name]: e["bbox"] for e in events if e["split"] == "dev"}


def image_key(claim: dict[str, Any]) -> str:
    """Claims about the same fire and period share their images."""
    return f"{claim['event']}_{claim['start']}_{claim['end']}"


def make_pair(
    kind: str, key: str, bbox: list[float], start: date, end: date, folder: Path = CACHE
) -> dict[str, Any]:
    west, south, east, north = bbox
    place = (west, south, east, north)
    size_m = max(make_grid(place).shape) * 20
    grid = make_grid(place, max(20, math.ceil(size_m / MAX_SIDE_PX)))
    resolution_m = abs(grid.resolution.y)
    pair: dict[str, Any] = {
        "resolution_m": resolution_m,
        "width_km": round(grid.shape[1] * resolution_m / 1000, 1),
        "height_km": round(grid.shape[0] * resolution_m / 1000, 1),
    }
    fire = kind == "wildfire"
    bands = BANDS if fire else WATER_BANDS
    days = (start - timedelta(days=1), end) if fire else comparison_days(start, end)
    for name, day, step in zip(("before", "after"), days, (-1, 1), strict=True):
        try:
            if fire:
                items, window = nearest_clear_pass(COLLECTION, place, grid, bands, day, step)
            else:
                items, window = closest_clear_pass(COLLECTION, place, grid, bands, day)
        except NoClearPass:
            pair[name] = None
            continue
        jpeg = to_jpeg(window, bands)
        (folder / f"{key}_{name}.jpg").write_bytes(jpeg)
        pair[name] = {
            "day": acquired(items[0]).date().isoformat(),
            "scene_ids": [item.id for item in items],
            "visible_share": round(window.visible_share, 3),
            "sha256": hashlib.sha256(jpeg).hexdigest(),
        }
    return pair


def make_images(kind: str) -> None:
    """The boxes hold only development events, so a test event stops this with a KeyError."""
    suffix = SUFFIX[kind]
    claims = json.loads((DATA / f"claims{suffix}_dev.json").read_text())
    by_key = {image_key(c): c for c in claims}
    boxes = dev_boxes(kind)

    def work(key: str) -> dict[str, Any]:
        claim = by_key[key]
        start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
        return make_pair(kind, key, boxes[claim["event"]], start, end)

    with ThreadPoolExecutor(AT_ONCE) as pool:
        pairs = dict(zip(by_key, pool.map(work, by_key), strict=True))
    path = DATA / f"images{suffix}_dev.json"
    path.write_text(json.dumps(pairs, indent=1, ensure_ascii=False) + "\n")
    missing = [k for k, p in pairs.items() if not (p["before"] and p["after"])]
    print(kind, len(pairs), "pairs,", len(missing), "without a clear image:", *missing)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("kind", nargs="?", choices=SUFFIX, help="only this type of claim")
    kind = parser.parse_args().kind
    CACHE.mkdir(parents=True, exist_ok=True)
    for name in [kind] if kind else SUFFIX:
        make_images(name)


if __name__ == "__main__":
    main()
