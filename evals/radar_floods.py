"""Can free radar images measure a flood? Compared with Copernicus EMS, on development floods.

Run by hand: uv run python -m evals.radar_floods FOLDER
FOLDER holds the raw answers that evals.floods saved. The first run takes about 5 minutes.

1. When did a radar satellite pass, compared with the time of the EMS maps?
2. Where EMS drew its map from a Sentinel-1 image: how much of it do we find in the same image?
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np
from pystac import Item
from rasterio.features import rasterize
from rasterio.warp import transform_geom
from shapely import from_wkt
from shapely.geometry import mapping

from evals.floods import ONE_IMAGE, OUTPUT, flooded
from evals.radar import group_radar_passes, read_radar, search_radar
from skywitness.imagery.search import acquired
from skywitness.imagery.window import make_grid

STORE = Path.home() / ".cache/skywitness/flood_radar"
DAYS_BEFORE = 50  # up to four passes of the same orbit, which returns every 12 days
PASSES_BEFORE = 3
RESOLUTION_M = 40  # coarser than the 20 m of the other checks, to smooth the grain
PIXEL_HA = RESOLUTION_M**2 / 10_000
DARK_DB = (-13, -14, -15, -16, -17)  # calm water sends little back
DROPS_DB = (2, 3, 4)

Json = dict[str, Any]


def in_time(value: str) -> datetime:
    return datetime.fromisoformat(value).replace(tzinfo=UTC)


def dev_floods() -> list[Json]:
    return [e for e in json.loads(OUTPUT.read_text()) if e["split"] == "dev"]


def passes_of(flood: Json) -> list[tuple[list[Item], list[list[Item]]]]:
    """Each pass from the first day to the last map, with earlier passes of the same orbit."""
    start, last = date.fromisoformat(flood["start"]), date.fromisoformat(flood["map_day"])
    items = search_radar(tuple(flood["bbox"]), start - timedelta(days=DAYS_BEFORE), last)
    found = []
    for passes in group_radar_passes(items).values():
        before = [p for p in passes if acquired(p[0]).date() < start][-PASSES_BEFORE:]
        found += [(p, before) for p in passes if acquired(p[0]).date() >= start and before]
    return found


def maps_from_radar(flood: Json, folder: Path) -> list[tuple[datetime, float]]:
    """Time and size of each finished map that was drawn from a single Sentinel-1 image."""
    event = json.loads((folder / f"{flood['code']}.json").read_text())["results"][0]
    aoi = next(a for a in event["aois"] if a["name"].strip() == flood["place"])
    maps = []
    for product in aoi["products"]:
        images = [i for i in product["images"] if i.get("acquisitionTime")]
        size = flooded(product, ONE_IMAGE)
        finished = product["version"]["statusCode"] == "F"
        if finished and size and len(images) == 1 and images[0].get("sensorName") == "Sentinel-1":
            maps.append((in_time(images[0]["acquisitionTime"]), size))
    return maps


def smooth(values: np.ndarray) -> np.ndarray:
    height, width = values.shape
    padded = np.pad(values, 1, mode="edge")
    around = [padded[y : y + height, x : x + width] for y in range(3) for x in range(3)]
    return np.mean(around, axis=0)


def compare(flood: Json, taken: datetime, size_ha: float) -> Json | None:
    """How much of the map each threshold finds in the image that the map was drawn from."""
    near = timedelta(hours=1)
    path = STORE / f"{flood['code']}_{taken:%Y%m%dT%H}.npz"
    if not path.exists():
        pair = next((p for p in passes_of(flood) if abs(acquired(p[0][0]) - taken) < near), None)
        if pair is None:
            return None
        grid = make_grid(tuple(flood["bbox"]), RESOLUTION_M)
        during, *before = (read_radar(items, grid).vv_db for items in (pair[0], *pair[1]))
        shape = transform_geom("EPSG:4326", str(grid.crs), mapping(from_wkt(flood["extent"])))
        inside = np.zeros(grid.shape, dtype=np.uint8)
        rasterize([shape], out=inside, transform=grid.transform)
        np.savez(path, before=np.nanmedian(before, axis=0), during=during, inside=inside > 0)
    stored = np.load(path)
    before, during = stored["before"], smooth(stored["during"])
    seen = stored["inside"] & np.isfinite(before) & np.isfinite(during)
    return {
        "name": f"{flood['place']}, {flood['country']}",
        "taken": taken,
        "ems_ha": size_ha,
        "ours_ha": {
            (dark, drop): float(
                (seen & (during <= dark) & (before - during >= drop)).sum() * PIXEL_HA
            )
            for dark in DARK_DB
            for drop in DROPS_DB
        },
    }


def print_timing(floods: list[Json], found: list[list[Any]]) -> None:
    from_start = []
    for flood, passes in zip(floods, found, strict=True):
        start = in_time(flood["start"])
        from_start.append(min(((acquired(p[0]) - start).days for p, _ in passes), default=None))
    print(f"{len(floods)} floods. First usable radar pass from the first day to the last map:\n")
    print(f"- none: {sum(d is None for d in from_start)}")
    for days in (1, 2, 4):
        hits = sum(d is not None and d < days for d in from_start)
        print(f"- within {days} day{'s' * (days > 1)}: {hits}")


def print_sizes(rows: list[Json]) -> None:
    print(f"\n{len(rows)} maps drawn from a Sentinel-1 image. Our size divided by the EMS size:\n")
    print("| Darker than | Fell by | Middle | Within 25% | Within a factor of two |")
    print("|---|---|---|---|---|")
    for key in rows[0]["ours_ha"]:
        ratios = [r["ours_ha"][key] / r["ems_ha"] for r in rows]
        near, half = (sum(1 / f <= r <= f for r in ratios) for f in (1.25, 2))
        n = len(ratios)
        print(
            f"| {key[0]} dB | {key[1]} dB | {median(ratios):.2f} | {near} of {n} | {half} of {n} |"
        )
    best = min(
        rows[0]["ours_ha"],
        key=lambda k: median(abs(r["ours_ha"][k] / r["ems_ha"] - 1) for r in rows),
    )
    print(f"\nWith the best of them, {best[0]} dB and {best[1]} dB:\n")
    print("| Place | Image | EMS, ha | Ours, ha |\n|---|---|---|---|")
    for r in rows:
        ours = r["ours_ha"][best]
        print(f"| {r['name']} | {r['taken']:%Y-%m-%d %H:%M} | {r['ems_ha']:,.0f} | {ours:,.0f} |")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    folder = parser.parse_args().folder
    STORE.mkdir(parents=True, exist_ok=True)
    floods = dev_floods()
    jobs = [(f, *m) for f in floods for m in maps_from_radar(f, folder)]
    with ThreadPoolExecutor(6) as pool:
        print_timing(floods, list(pool.map(passes_of, floods)))
        rows = [r for r in pool.map(lambda job: compare(*job), jobs) if r]
    print_sizes(rows)


if __name__ == "__main__":
    main()
