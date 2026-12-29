"""Compare forest thresholds with the Hansen loss map, on development places only.

Run by hand: uv run python -m evals.forest_thresholds
The first run loads about 1.5 GB of images and takes about 15 minutes. Later runs take seconds.
"""

import json
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
from datetime import date
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

from evals.images import DATA
from evals.pipeline import confirmed_places
from skywitness import pipeline
from skywitness.imagery.forest_map import FOREST_COVER, read_grid
from skywitness.imagery.search import acquired, middle
from skywitness.imagery.select import NoClearPass, closest_clear_pass
from skywitness.imagery.window import Window, make_grid
from skywitness.measure.forest import NIR, SWIR, comparison_days, lost_pixels, period_share

STORE = Path.home() / ".cache/skywitness/forest_yearly"
TODAY = date(2026, 12, 27)  # fixed, so that later runs compare the same images
SPREADS = (2.5, 3, 4, 5, 6, 7)
OPTIONS = ((4, 6, 2.5), (5, 6, 2.5), (5, 6, 3), (5, 5, 3))  # main, strict, loose
TIMES_TOO_LARGE = (1, 2, 3, 5, 10)
MIN_LOST_HA = 50  # below this, a small difference is a large share
PIXEL_HA = pipeline.RESOLUTION_M**2 / 10_000

Json = dict[str, Any]
Period = tuple[str, str, str]


def claims() -> list[Json]:
    return json.loads((DATA / "claims_forest_dev.json").read_text())


def path_of(name: str, day: date | None) -> Path:
    return STORE / f"{name.replace(' ', '_')}_{day}.npz"


def image_days(period: Period, box: Any) -> list[date]:
    start, end = map(date.fromisoformat, period[1:])
    return comparison_days(start, end, middle(box), TODAY)


def store(name: str, box: Any, day: date | None) -> None:
    path, grid = path_of(name, day), make_grid(box, pipeline.RESOLUTION_M)
    if path.exists():
        return
    if day is None:
        cover, loss = (read_grid(layer, box, grid) for layer in ("treecover2000", "lossyear"))
        np.savez(path, cover=cover, loss=loss)
        return
    try:
        items, seen = closest_clear_pass("sentinel-2-l2a", box, grid, (NIR, SWIR), day)
    except NoClearPass:
        np.savez(path, none=1)
        return
    nir, swir = (seen.bands[band].astype("f2") for band in (NIR, SWIR))
    taken = str(acquired(items[0]).date())
    np.savez(path, nir=nir, swir=swir, clear=seen.clear, water=seen.water, day=taken)


def measure(period: Period, box: Any) -> Json | None:
    """Lost hectares per threshold and by Hansen. None if the first or last image is cloudy."""
    stored = [np.load(path_of(period[0], day)) for day in image_days(period, box)]
    if "none" in stored[0] or "none" in stored[-1]:
        return None
    images = [
        (
            date.fromisoformat(str(s["day"])),
            Window(
                {NIR: s["nir"].astype("f4"), SWIR: s["swir"].astype("f4")}, s["clear"], s["water"]
            ),
        )
        for s in stored
        if "none" not in s
    ]
    windows = [window for _, window in images]
    first, last = images[0][0], images[-1][0]
    claimed_from, claimed_to = map(date.fromisoformat, period[1:])
    maps = np.load(path_of(period[0], None))
    visible = windows[0].clear & windows[-1].clear
    forest = (maps["cover"] >= FOREST_COVER) & ~windows[0].water & visible

    def hectares(area: np.ndarray) -> float:
        return float((area & visible).sum() * PIXEL_HA / visible.mean())

    def share_of_year(year: int) -> float:
        """Hansen has whole years, but the first and the last image lie inside one."""
        start, end = max(date(year, 1, 1), first), min(date(year + 1, 1, 1), last)
        return max(0, (end - start).days) / 365.25

    return {
        "lost": {s: hectares(lost_pixels(windows, maps["cover"], s)) for s in SPREADS},
        "hansen": sum(
            hectares(forest & (maps["loss"] == year - 2000)) * share_of_year(year)
            for year in range(first.year, last.year + 1)
        ),
        "forest": hectares(forest),
        "visible": float(visible.mean()),
        "share": period_share(claimed_from, claimed_to, first, last),
    }


def evidence(found: Json, option: tuple[float, float, float]) -> Json:
    main, strict, loose = option
    low = found["lost"][strict] * found["visible"] * found["share"]
    return {
        "best": found["lost"][main],
        "low": min(low, found["lost"][main]),
        "high": found["lost"][loose],
        "visible_share": found["visible"],
        "unit": "ha",
        "forest_ha": found["forest"],
    }


def outcome(claimed: float, measured: Json) -> str:
    claim = {
        "type": "forest_loss",
        "claimed": claimed,
        "claimed_unit": "ha",
        "comparison": "about",
        "dried_up": False,
    }
    return pipeline.judge(claim, measured)["verdict"]["outcome"]


def print_sizes(found: list[Json]) -> None:
    print("\n| Spreads | Middle ratio to Hansen | Median difference | Within a factor of two |")
    print("|---|---|---|---|")
    for s in SPREADS:
        ratios = [f["lost"][s] / f["hansen"] for f in found]
        near = np.mean([0.5 <= r <= 2 for r in ratios])
        apart = median(abs(r - 1) for r in ratios)
        print(f"| {s} | {median(ratios):.2f} | {apart:.0%} | {near:.0%} |")


def print_options(found: dict[Period, Json]) -> None:
    rows = [(c, found[key]) for c in claims() if (key := period_of(c)) in found]
    true = [(c, f) for c, f in rows if c["verdict"] == "supported"]
    print("\n| Main, strict, loose | Hansen in range | Wrong verdicts | ", end="")
    print(" | ".join(f"{n} x too large" for n in TIMES_TOO_LARGE) + " |")
    print("|---" * (3 + len(TIMES_TOO_LARGE)) + "|")
    for option in OPTIONS:
        ranges = [(evidence(f, option), f["hansen"]) for f in found.values()]
        inside = np.mean([e["low"] <= hansen <= e["high"] for e, hansen in ranges])
        wrong = sum(
            outcome(c["claimed_ha"], evidence(f, option)) not in (c["verdict"], "cannot_tell")
            for c, f in rows
        )
        caught = [
            np.mean(
                [
                    outcome(n * c["claimed_ha"], evidence(f, option)) == "contradicted"
                    for c, f in true
                ]
            )
            for n in TIMES_TOO_LARGE
        ]
        cells = " | ".join(f"{share:.0%}" for share in caught)
        print(f"| {option} | {inside:.0%} | {wrong} of {len(rows)} | {cells} |")


def period_of(claim: Json) -> Period:
    return claim["event"], claim["start"], claim["end"]


def main() -> None:
    STORE.mkdir(parents=True, exist_ok=True)
    places = confirmed_places("forest_loss")
    boxes = {
        period_of(c): pipeline.searched_box(places[c["event"]], "forest_loss") for c in claims()
    }
    needed = {
        (period[0], box, day)
        for period, box in boxes.items()
        for day in (None, *image_days(period, box))
    }
    with ThreadPoolExecutor(16) as pool:
        list(pool.map(lambda job: store(*job), needed))
    with ProcessPoolExecutor(6) as pool:
        measured = dict(zip(boxes, pool.map(measure, boxes, boxes.values()), strict=True))
    found = {period: m for period, m in measured.items() if m is not None}
    large = {period: m for period, m in found.items() if m["hansen"] >= MIN_LOST_HA}
    print(f"{len(measured)} places and periods, {len(found)} with clear images, {len(large)} with")
    print(f"at least {MIN_LOST_HA} ha of loss. Sizes are compared for these.")
    print_sizes(list(large.values()))
    print_options(found)


if __name__ == "__main__":
    main()
