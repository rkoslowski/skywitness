"""Command line entry point."""

import argparse
import json
import sys
from dataclasses import asdict, dataclass
from datetime import date
from typing import Any

import psycopg
from pystac import Item

from skywitness import graph, website
from skywitness.card import as_text, title
from skywitness.imagery.offset import STORED_OFFSET
from skywitness.imagery.search import Bbox, acquired
from skywitness.imagery.select import NoClearPass, nearest_clear_pass
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, make_grid
from skywitness.measure import wildfire
from skywitness.verdict import explain
from skywitness.version import code_version

Record = dict[str, Any]

RESOLUTION_M = 20


@dataclass(frozen=True)
class Scene:
    day: str
    ids: list[str]
    visible_share: float


def describe(items: list[Item], window: Window) -> Scene:
    day = acquired(items[0]).date().isoformat()
    return Scene(day, [item.id for item in items], round(window.visible_share, 4))


def measure(args: argparse.Namespace) -> None:
    bbox: Bbox = tuple(args.bbox)
    grid = make_grid(bbox, RESOLUTION_M)
    try:
        before_items, before = nearest_clear_pass(
            args.collection, bbox, grid, wildfire.BANDS, args.before, -1
        )
        after_items, after = nearest_clear_pass(
            args.collection, bbox, grid, wildfire.BANDS, args.after, 1
        )
    except NoClearPass as error:
        sys.exit(str(error))
    result = wildfire.measure_burnt_area(before, after, RESOLUTION_M**2 / 10_000)
    scenes = {"before": describe(before_items, before), "after": describe(after_items, after)}
    enough = result.visible_share >= MIN_VISIBLE_SHARE

    if args.json:
        record = {
            "bbox": bbox,
            "collection": args.collection,
            "stored_offset": STORED_OFFSET[args.collection],
            "resolution_m": RESOLUTION_M,
            "scenes": {name: asdict(scene) for name, scene in scenes.items()},
            "method": asdict(wildfire.METHOD),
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
        print(f"Too little to judge: at least {MIN_VISIBLE_SHARE:.0%} is needed.")
    years = sorted({scene.day[:4] for scene in scenes.values()})
    print(f"Contains modified Copernicus Sentinel data {', '.join(years)}")


def show(check: Record) -> None:
    """Print the question or the result of a check, and how to go on."""
    if check["status"] == "done":
        print(as_text(check))
        return
    if check["status"] == "running":
        print(f"This check is still running. Look again with: skywitness show {check['id']}")
        return
    if check["status"] == "stopped":
        print(f"This check was interrupted. Go on with: skywitness resume {check['id']}")
        return
    question = check["question"]
    claim = question["claim"]
    size = claim["claimed"] and explain.amount(claim["claimed"], claim["claimed_unit"])
    print(f"Claim: {claim['type'].replace('_', ' ')}, {size or 'no size'}")
    print(f"Dates: {claim['start'] or 'start not named'} to {claim['end']}")
    if question["problem"]:
        print(f"Problem: {question['problem']}")
    print(f"Place in the claim: {claim['place']}. Which one is meant?")
    for number, place in enumerate(question["places"], 1):
        west, south, east, north = place["bbox"]
        center = f"{(south + north) / 2:.3f}, {(west + east) / 2:.3f}"
        print(f"  {number}  {place['name']} ({place['kind']}, at {center})")
    if not claim["start"]:
        print("The claim does not say when it began, so add --start YYYY-MM-DD.")
    print(f"""
Nothing is measured before you confirm. Choose one:
  skywitness confirm {check["id"]} --place 1
  skywitness confirm {check["id"]} --search "another name"
  skywitness confirm {check["id"]} --bbox WEST SOUTH EAST NORTH
Add --start and --end to correct the dates.""")


def show_reports(checks: graph.Checks) -> None:
    reports = checks.reports()
    if not reports:
        print("No reports of wrong results.")
    for report in reports:
        # Anybody can write one, so leave out what would control the terminal.
        name, text = (
            "".join(c for c in written if c.isprintable() or c == "\n")
            for written in (title(checks.get(report["run"])), report["text"])
        )
        print(f"{report['sent'][:16].replace('T', ' ')}  {name}")
        print(f"  skywitness show {report['run']}")
        print("\n".join(f"  > {line}" for line in text.splitlines()) + "\n")


def run_check(args: argparse.Namespace) -> None:
    try:
        _run_check(args)
    except psycopg.OperationalError as error:
        sys.exit(f"The database did not answer: {error}\nStart it with: deploy/dev_db.sh")


def _run_check(args: argparse.Namespace) -> None:
    website.delete_old_pictures()
    with graph.open_checks() as checks:
        try:
            if args.command == "check":
                show(checks.start(args.text))
            elif args.command == "show":
                show(checks.get(args.id))
            elif args.command == "resume":
                show(checks.resume(args.id))
            elif args.command == "reports":
                show_reports(checks)
            else:
                answer = {k: getattr(args, k) for k in ("search", "bbox", "start", "end")}
                answer["place"] = None if args.place is None else args.place - 1
                given = {k: v for k, v in answer.items() if v is not None}
                show(checks.confirm(args.id, given))
        except KeyError:
            sys.exit(f"There is no check {args.id}.")
        except ValueError as error:
            sys.exit(str(error))
        except OSError as error:
            hint = f"Go on with: skywitness resume {args.id}" if "id" in args else "Try again."
            sys.exit(f"A service did not answer: {error}\n{hint}")


def main() -> None:
    parser = argparse.ArgumentParser(prog="skywitness")
    commands = parser.add_subparsers(required=True, dest="command")
    check = commands.add_parser("check", help="check a claim, stops to confirm the place")
    check.add_argument("text", help="the claim, in English")
    confirm = commands.add_parser("confirm", help="confirm or correct the place and dates")
    where = confirm.add_mutually_exclusive_group(required=True)
    where.add_argument("--place", type=int, help="number in the list, starting at 1")
    where.add_argument("--search", help="look for another name")
    where.add_argument(
        "--bbox", nargs=4, type=float, metavar=("WEST", "SOUTH", "EAST", "NORTH"), help="in degrees"
    )
    for name in ("--start", "--end"):
        confirm.add_argument(name, help="YYYY-MM-DD, if the claim was read wrongly")
    show_parser = commands.add_parser("show", help="show a saved check")
    resume = commands.add_parser("resume", help="go on after an interruption")
    for cmd in (confirm, show_parser, resume):
        cmd.add_argument("id")
        cmd.set_defaults(run=run_check)
    reports = commands.add_parser("reports", help="read what people reported as wrong")
    for cmd in (check, reports):
        cmd.set_defaults(run=run_check)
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
    if args.command == "measure" and args.before >= args.after:
        sys.exit("--before must be earlier than --after")
    args.run(args)
