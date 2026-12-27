"""Make the before and after images for the vision baseline.

Run by hand: uv run python -m evals.images
The images go to a cache outside the repository. evals/data/images_dev.json lists the scenes and a
checksum of every image, so that recorded answers can be replayed without the images.
"""

import hashlib
import json
import math
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
from rasterio.io import MemoryFile

from skywitness.imagery.search import acquired
from skywitness.imagery.select import NoClearPass, nearest_clear_pass
from skywitness.imagery.window import Window, make_grid

DATA = Path(__file__).parent / "data"
CACHE = Path(os.environ.get("SKYWITNESS_CACHE", "~/.cache/skywitness")).expanduser() / "evals"
COLLECTION = "sentinel-2-l2a"
MAX_SIDE_PX = 768

# Shown as red, green and blue. Burnt ground is bright in the first and dark in the second.
BANDS = ("swir22", "nir08", "red")
BRIGHTEST = 0.4  # reflectance shown as full brightness


def to_jpeg(window: Window) -> bytes:
    layers = np.stack([np.nan_to_num(window.bands[band]) for band in BANDS])
    pixels = (np.clip(layers / BRIGHTEST, 0, 1) * 255).astype("uint8")
    _, height, width = pixels.shape
    with MemoryFile() as memory:
        with memory.open(
            driver="JPEG", width=width, height=height, count=3, dtype="uint8", QUALITY=85
        ) as image:
            image.write(pixels)
        return memory.read()


def image_key(claim: dict[str, Any]) -> str:
    """Claims about the same fire and period share their images."""
    return f"{claim['event']}_{claim['start']}_{claim['end']}"


def make_pair(key: str, bbox: list[float], start: date, end: date) -> dict[str, Any]:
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
    for name, day, step in (("before", start - timedelta(days=1), -1), ("after", end, 1)):
        try:
            items, window = nearest_clear_pass(COLLECTION, place, grid, BANDS, day, step)
        except NoClearPass:
            pair[name] = None
            continue
        jpeg = to_jpeg(window)
        (CACHE / f"{key}_{name}.jpg").write_bytes(jpeg)
        pair[name] = {
            "day": acquired(items[0]).date().isoformat(),
            "scene_ids": [item.id for item in items],
            "visible_share": round(window.visible_share, 3),
            "sha256": hashlib.sha256(jpeg).hexdigest(),
        }
    return pair


def main() -> None:
    CACHE.mkdir(parents=True, exist_ok=True)
    events = {e["code"]: e for e in json.loads((DATA / "fires.json").read_text())}
    claims = {image_key(c): c for c in json.loads((DATA / "claims_dev.json").read_text())}

    def work(key: str) -> dict[str, Any]:
        claim = claims[key]
        start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
        return make_pair(key, events[claim["event"]]["bbox"], start, end)

    with ThreadPoolExecutor(5) as pool:
        pairs = dict(zip(claims, pool.map(work, claims), strict=True))
    path = DATA / "images_dev.json"
    path.write_text(json.dumps(pairs, indent=1) + "\n")
    missing = [k for k, p in pairs.items() if not (p["before"] and p["after"])]
    print(len(pairs), "pairs,", len(missing), "without a clear image:", *missing)


if __name__ == "__main__":
    main()
