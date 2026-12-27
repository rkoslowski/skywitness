"""Compare measured burnt areas with the final Copernicus EMS maps, on development fires.

uv run python -m evals.areas              print the tables from the stored measurements, no network
uv run python -m evals.areas --measure    read the images again first, about 2 minutes
"""

import argparse
import json
import math
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from statistics import median
from typing import Any

import numpy as np

from evals.claims import period
from skywitness.cli import RESOLUTION_M, code_version, describe
from skywitness.imagery.select import NoClearPass, nearest_clear_pass
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, make_grid
from skywitness.measure.wildfire import (
    BANDS,
    BURNT_DNBR,
    LOOSE_DNBR,
    burn_index,
    measure_burnt_area,
)

DATA = Path(__file__).parent / "data"
MEASURED = DATA / "areas_dev.json"
COLLECTION = "sentinel-2-l2a"
PIXEL_HA = RESOLUTION_M**2 / 10_000

# Mostly waiting for the network, so more at once than there are processor cores.
FIRES_AT_ONCE = 10

# map: up to the day of the EMS image, so both show the same state of the fire.
# claim: the period named in the claim, often a whole month. This is all the pipeline will know.
DATE_RULES = ("map", "claim")
STEPS = range(10, 51)  # thresholds in hundredths of dNBR
SPARSE_NBR = 0.12  # only used to group the fires in the report
LOW_OPTIONS = (27, 28, 30, 32, 35, 40, 44)

Json = dict[str, Any]


def dev_fires() -> list[Json]:
    """The test fires are dropped here, before anything else can see them."""
    return [e for e in json.loads((DATA / "fires.json").read_text()) if e["split"] == "dev"]


def search_days(fire: Json, rule: str) -> tuple[date, date]:
    """Use the last clear pass up to the first day, and the first one from the second day."""
    start, end = date.fromisoformat(fire["start"]), date.fromisoformat(fire["map_day"])
    if rule == "claim":
        start, end, _ = period(start, end)
    return start - timedelta(days=1), end


def area_by_threshold(before: Window, after: Window) -> dict[str, float]:
    """Visible hectares at or above each threshold, counted as in `measure_burnt_area`."""
    change = burn_index(before) - burn_index(after)
    land = before.clear & after.clear & ~before.water & np.isfinite(change)
    values = change[land]
    return {str(s): round(float((values >= s / 100).sum() * PIXEL_HA), 2) for s in STEPS}


def measure_fire(fire: Json, rule: str) -> Json:
    west, south, east, north = fire["bbox"]
    bbox = (west, south, east, north)
    grid = make_grid(bbox, RESOLUTION_M)
    first, last = search_days(fire, rule)
    record: Json = {"event": fire["code"], "dates": rule}
    try:
        before_items, before = nearest_clear_pass(COLLECTION, bbox, grid, BANDS, first, -1)
        after_items, after = nearest_clear_pass(COLLECTION, bbox, grid, BANDS, last, 1)
    except NoClearPass as error:
        return record | {"error": str(error)}
    result = measure_burnt_area(before, after, PIXEL_HA)
    change = burn_index(before) - burn_index(after)
    changed = before.clear & after.clear & ~before.water & (change >= LOOSE_DNBR)
    scenes = {"before": describe(before_items, before), "after": describe(after_items, after)}
    return record | {
        "scenes": {
            name: {"day": s.day, "ids": s.ids, "visible_share": s.visible_share}
            for name, s in scenes.items()
        },
        "area_ha": round(result.area_ha, 2),
        "low_ha": round(result.low_ha, 2),
        "high_ha": round(result.high_ha, 2),
        "visible_share": round(result.visible_share, 4),
        "nbr_before": round(float(np.median(burn_index(before)[changed])), 3),
        "visible_ha_by_dnbr": area_by_threshold(before, after),
    }


def measure_all() -> None:
    jobs = [(fire, rule) for rule in DATE_RULES for fire in dev_fires()]
    with ThreadPoolExecutor(FIRES_AT_ONCE) as pool:
        records = list(pool.map(lambda job: measure_fire(*job), jobs))
    # One line per measurement: the threshold lists are long.
    lines = ",\n".join(" " + json.dumps(r) for r in records)
    head = json.dumps({"code_version": code_version(), "collection": COLLECTION})[1:-1]
    MEASURED.write_text(f'{{{head}, "fires": [\n{lines}\n]}}\n')


def verdict(claimed_ha: float, area_ha: float, low_ha: float, high_ha: float) -> str:
    """The "about X" row of SPEC section 6. Only for this report, until verdict/ exists.

    The whole range from low to high counts, not only its two ends. Otherwise a very low bound
    can jump past the matching band, and a wider range would give a more confident answer.
    """
    ratio = claimed_ha / area_ha if area_ha else math.inf
    least = claimed_ha / high_ha if high_ha else math.inf
    most = claimed_ha / low_ha if low_ha else math.inf
    if 0.75 <= ratio <= 1.25:
        return "supported" if least >= 0.5 and most <= 1.5 else "cannot_tell"
    if ratio < 0.5:
        return "contradicted" if most < 0.75 else "cannot_tell"
    if ratio > 1.5:
        return "contradicted" if least > 1.25 else "cannot_tell"
    return "cannot_tell"


def low_at(record: Json, step: int) -> float:
    return record["visible_ha_by_dnbr"][str(step)]


def strictest_needed(records: list[Json], ems: dict[str, float]) -> int:
    """The smallest threshold at which no low bound is above its EMS value."""
    return next(s for s in STEPS if all(low_at(r, s) <= ems[r["event"]] for r in records))


def held_out_hits(records: list[Json], ems: dict[str, float]) -> int:
    """Choose the threshold without one fire, then test it on that fire. Repeat for each."""
    hits = 0
    for record in records:
        others = [r for r in records if r is not record]
        hits += low_at(record, strictest_needed(others, ems)) <= ems[record["event"]]
    return hits


def print_fires(records: list[Json], fires: dict[str, Json]) -> None:
    print("| Fire | Before | After | Visible | EMS | Measured | Low to high | Error | In range |")
    print("|---|---|---|---|---|---|---|---|---|")
    for r in records:
        fire = fires[r["event"]]
        name = f"{fire['place']} ({r['event']})"
        if "error" in r:
            print(f"| {name} | | | | {fire['burnt_ha']:,.0f} | {r['error']} | | | |")
            continue
        ems, low, high = fire["burnt_ha"], r["low_ha"], r["high_ha"]
        place = "yes" if low <= ems <= high else "below" if ems < low else "above"
        print(
            f"| {name} | {r['scenes']['before']['day']} | {r['scenes']['after']['day']} "
            f"| {r['visible_share']:.0%} | {ems:,.0f} | {r['area_ha']:,.0f} "
            f"| {low:,.0f} to {high:,.0f} | {r['area_ha'] / ems - 1:+.0%} | {place} |"
        )


def print_summary(records: list[Json], ems: dict[str, float]) -> None:
    errors = {r["event"]: r["area_ha"] / ems[r["event"]] - 1 for r in records}
    sizes = sorted(abs(e) for e in errors.values())
    n = len(records)
    print(f"\n- Fires measured: {n}")
    print(f"- Median absolute error: {median(sizes):.1%}, largest {sizes[-1]:.1%}")
    print(f"- Median signed error: {median(errors.values()):+.1%}")
    print(f"- Measured too small: {sum(e < 0 for e in errors.values())} of {n}")
    print(f"- Within 15%: {sum(s <= 0.15 for s in sizes)} of {n}")
    print(f"- Within 25%: {sum(s <= 0.25 for s in sizes)} of {n}")
    sparse = [errors[r["event"]] for r in records if r["nbr_before"] < SPARSE_NBR]
    dense = [errors[r["event"]] for r in records if r["nbr_before"] >= SPARSE_NBR]
    print(
        f"- NBR before the fire below {SPARSE_NBR}: {len(sparse)} fires, "
        f"median {median(sparse):+.0%}"
    )
    print(
        f"- NBR before the fire {SPARSE_NBR} or more: {len(dense)} fires, "
        f"median {median(dense):+.0%}"
    )


def print_low_options(records: list[Json], ems: dict[str, float], claims: list[Json]) -> None:
    n = len(records)
    by_event = {r["event"]: r for r in records}
    claims = [c for c in claims if c["event"] in by_event and c["variant"] != "wrong_date"]
    true = [c for c in claims if c["variant"] == "true"]
    false = [c for c in claims if c["variant"] != "true"]

    def answers(step: int, group: list[Json]) -> list[tuple[str, str]]:
        pairs = []
        for c in group:
            r = by_event[c["event"]]
            got = verdict(c["claimed_ha"], r["area_ha"], low_at(r, step), r["high_ha"])
            if r["visible_share"] < MIN_VISIBLE_SHARE:
                got = "cannot_tell"
            pairs.append((c["verdict"], got))
        return pairs

    def right(pairs: list[tuple[str, str]]) -> int:
        return sum(want == got for want, got in pairs)

    print("\n| Low bound at dNBR | EMS not below low | EMS in range | Mean low / EMS", end=" ")
    print("| True claims right | False areas right | Wrong verdicts |")
    print("|---|---|---|---|---|---|---|")
    for step in LOW_OPTIONS:
        lows = {r["event"]: low_at(r, step) for r in records}
        above = sum(lows[e] <= ems[e] for e in lows)
        inside = sum(lows[r["event"]] <= ems[r["event"]] <= r["high_ha"] for r in records)
        share = sum(lows[e] / ems[e] for e in lows) / n
        yes, no = answers(step, true), answers(step, false)
        wrong = sum(g not in (w, "cannot_tell") for w, g in yes + no)
        print(
            f"| {step / 100:.2f} | {above} of {n} | {inside} of {n} | {share:.0%} "
            f"| {right(yes)} of {len(yes)} | {right(no)} of {len(no)} | {wrong} |"
        )
    print(
        f"\n- Smallest threshold that covers all {n} fires: {strictest_needed(records, ems) / 100}"
    )
    print(
        f"- Chosen without a fire, then tested on it: {held_out_hits(records, ems)} of {n} covered"
    )


def report() -> None:
    fires = {f["code"]: f for f in dev_fires()}
    ems = {code: f["burnt_ha"] for code, f in fires.items()}
    claims = json.loads((DATA / "claims_dev.json").read_text())
    measured = json.loads(MEASURED.read_text())
    print(f"Thresholds: burnt {BURNT_DNBR}, loose {LOOSE_DNBR}. Areas in hectares.")
    for rule in DATE_RULES:
        records = [r for r in measured["fires"] if r["dates"] == rule]
        usable = [r for r in records if "error" not in r]
        print(f"\n## Dates from the {rule}\n")
        print_fires(records, fires)
        print_summary(usable, ems)
        print_low_options(usable, ems, claims)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", action="store_true", help="read the images again")
    if parser.parse_args().measure:
        measure_all()
    report()


if __name__ == "__main__":
    main()
