"""Compare measured water loss with JRC Global Surface Water, on development reservoirs.

uv run python -m evals.water              print the table from the stored measurements, no network
uv run python -m evals.water --measure    read the images again first, about 1 minute
"""

import argparse
import calendar
import json
from concurrent.futures import ThreadPoolExecutor
from dataclasses import asdict
from datetime import date
from statistics import median

from evals.areas import COLLECTION, DATA, PIXEL_HA, Json
from evals.reservoirs import OUTPUT
from skywitness.cli import RESOLUTION_M, describe
from skywitness.imagery.select import NoClearPass, closest_clear_pass
from skywitness.imagery.window import make_grid
from skywitness.measure.water import BANDS, comparison_days, measure_water_loss
from skywitness.version import code_version

MEASURED = DATA / "water_dev.json"


def dev_lakes() -> list[Json]:
    """The test reservoirs are dropped here, before anything else can see them."""
    return [lake for lake in json.loads(OUTPUT.read_text()) if lake["split"] == "dev"]


def month_days(month: str) -> tuple[date, date]:
    first = date.fromisoformat(f"{month}-01")
    return first, first.replace(day=calendar.monthrange(first.year, first.month)[1])


def measure_lake(lake: Json) -> Json:
    west, south, east, north = lake["bbox"]
    bbox = (west, south, east, north)
    grid = make_grid(bbox, RESOLUTION_M)
    days = comparison_days(month_days(lake["before"])[0], month_days(lake["after"])[1])
    record: Json = {"name": lake["name"]}
    try:
        passes = [closest_clear_pass(COLLECTION, bbox, grid, BANDS, day) for day in days]
    except NoClearPass as error:
        return record | {"error": str(error)}
    (before_items, before), (after_items, after) = passes
    result = measure_water_loss(before, after, PIXEL_HA)
    return record | {
        "before": asdict(describe(before_items, before)),
        "after": asdict(describe(after_items, after)),
        **{name: round(value, 4) for name, value in asdict(result).items()},
    }


def report() -> None:
    lakes = {lake["name"]: lake for lake in dev_lakes()}
    records = json.loads(MEASURED.read_text())["lakes"]
    print("| Reservoir | Before | After | Visible | JRC loss, ha | Measured | Low to high ", end="")
    print("| Error | JRC loss | Measured | Low to high |")
    print("|---|---|---|---|---|---|---|---|---|---|---|")
    errors, points, inside = [], [], 0
    for r in records:
        lake = lakes[r["name"]]
        if "error" in r:
            print(f"| {r['name']} | {r['error']} |")
            continue
        errors.append(r["loss_ha"] / lake["loss_ha"] - 1)
        points.append(r["loss_percent"] - lake["loss_percent"])
        inside += r["low_ha"] <= lake["loss_ha"] <= r["high_ha"]
        print(
            f"| {r['name']} | {r['before']['day']} | {r['after']['day']} "
            f"| {r['visible_share']:.0%} | {lake['loss_ha']:,.0f} | {r['loss_ha']:,.0f} "
            f"| {r['low_ha']:,.0f} to {r['high_ha']:,.0f} | {errors[-1]:+.0%} "
            f"| {lake['loss_percent']:.0f}% | {r['loss_percent']:.0f}% "
            f"| {r['low_percent']:.0f} to {r['high_percent']:.0f}% |"
        )
    n = len(errors)
    print(f"\n- Reservoirs measured: {n} of {len(records)}")
    print(f"- Median absolute error of the lost area: {median(map(abs, errors)):.1%}")
    print(f"- Largest error: {max(map(abs, errors)):.1%}")
    print(f"- Within 25%: {sum(abs(e) <= 0.25 for e in errors)} of {n}")
    print(f"- JRC value within the range: {inside} of {n}")
    print(f"- Median difference in percent lost: {median(map(abs, points)):.1f} points")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--measure", action="store_true", help="read the images again")
    if parser.parse_args().measure:
        lakes = dev_lakes()
        with ThreadPoolExecutor(len(lakes)) as pool:
            records = list(pool.map(measure_lake, lakes))
        lines = ",\n".join(" " + json.dumps(r, ensure_ascii=False) for r in records)
        head = json.dumps({"code_version": code_version(), "collection": COLLECTION})[1:-1]
        MEASURED.write_text(f'{{{head}, "lakes": [\n{lines}\n]}}\n')
    report()


if __name__ == "__main__":
    main()
