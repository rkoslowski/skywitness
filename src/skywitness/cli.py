"""Command line entry point."""

import argparse
import json
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from importlib.metadata import version
from pathlib import Path

from odc.geo.geobox import GeoBox
from pystac import Item

from skywitness.imagery.offset import STORED_OFFSET
from skywitness.imagery.search import Bbox, acquired, group_passes, search_items
from skywitness.imagery.window import Window, make_grid, read_window
from skywitness.measure import wildfire

SEARCH_DAYS = 30
RESOLUTION_M = 20


@dataclass(frozen=True)
class Scene:
    day: str
    ids: list[str]
    visible_share: float


def nearest_clear_pass(
    collection: str, bbox: Bbox, grid: GeoBox, day: date, step: int
) -> tuple[list[Item], Window]:
    """The closest usable pass on or before `day` (step -1), or on or after it (step 1)."""
    other = day + step * timedelta(days=SEARCH_DAYS)
    passes = group_passes(search_items(collection, bbox, min(day, other), max(day, other)))
    for items in passes[::step]:
        window = read_window(items, wildfire.BANDS, grid)
        if window.visible_share >= wildfire.MIN_VISIBLE_SHARE:
            return items, window
    raise SystemExit(f"No clear enough scene between {min(day, other)} and {max(day, other)}.")


def describe(items: list[Item], window: Window) -> Scene:
    day = acquired(items[0]).date().isoformat()
    return Scene(day, [item.id for item in items], round(window.visible_share, 4))


def code_version() -> str:
    """The commit when run from a checkout, so that a measurement can be repeated."""
    try:
        commit = subprocess.run(
            ["git", "describe", "--always", "--dirty"],
            cwd=Path(__file__).parent,
            capture_output=True,
            text=True,
            check=True,
        ).stdout.strip()
    except (OSError, subprocess.CalledProcessError):
        return version("skywitness")
    return f"{version('skywitness')}+{commit}"


def measure(args: argparse.Namespace) -> None:
    bbox: Bbox = tuple(args.bbox)
    grid = make_grid(bbox, RESOLUTION_M)
    before_items, before = nearest_clear_pass(args.collection, bbox, grid, args.before, -1)
    after_items, after = nearest_clear_pass(args.collection, bbox, grid, args.after, 1)
    result = wildfire.measure_burnt_area(before, after, RESOLUTION_M**2 / 10_000)
    scenes = {"before": describe(before_items, before), "after": describe(after_items, after)}
    enough = result.visible_share >= wildfire.MIN_VISIBLE_SHARE

    if args.json:
        record = {
            "bbox": bbox,
            "collection": args.collection,
            "stored_offset": STORED_OFFSET[args.collection],
            "resolution_m": RESOLUTION_M,
            "scenes": {name: asdict(scene) for name, scene in scenes.items()},
            "thresholds": {"burnt": wildfire.BURNT_DNBR, "loose": wildfire.LOOSE_DNBR},
            "burnt": asdict(result),
            "enough_visible": enough,
            "code_version": code_version(),
        }
        print(json.dumps(record, indent=2))
        return

    for name, scene in scenes.items():
        print(f"{name:<8}{scene.day}  {', '.join(scene.ids)}  visible {scene.visible_share:.1%}")
    print(
        f"Burnt   {result.area_ha:,.0f} ha (low {result.low_ha:,.0f}, high {result.high_ha:,.0f})"
    )
    print(f"Visible {result.visible_share:.1%} in both images, at {RESOLUTION_M} m resolution")
    if not enough:
        print(f"Too little to judge: at least {wildfire.MIN_VISIBLE_SHARE:.0%} is needed.")
    years = sorted({scene.day[:4] for scene in scenes.values()})
    print(f"Contains modified Copernicus Sentinel data {', '.join(years)}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="skywitness")
    commands = parser.add_subparsers(required=True)
    cmd = commands.add_parser("measure", help="measure the burnt area of one wildfire")
    cmd.add_argument(
        "--bbox", nargs=4, type=float, required=True, metavar=("WEST", "SOUTH", "EAST", "NORTH")
    )
    cmd.add_argument(
        "--before",
        type=date.fromisoformat,
        required=True,
        help="use the last clear pass up to here",
    )
    cmd.add_argument(
        "--after", type=date.fromisoformat, required=True, help="use the first clear pass from here"
    )
    cmd.add_argument("--collection", choices=sorted(STORED_OFFSET), default="sentinel-2-l2a")
    cmd.add_argument("--json", action="store_true", help="print the full record")
    cmd.set_defaults(run=measure)
    args = parser.parse_args()
    if args.before >= args.after:
        sys.exit("--before must be earlier than --after")
    args.run(args)
