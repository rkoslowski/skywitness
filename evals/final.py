"""Run everything once on the frozen test set. The rules are in reports/2026-12-29-test-plan.md.

uv run python -m evals.final expect               the same report for the recorded development
                                                  claims, no network
uv run python -m evals.final rehearse             a real run on a few development events
uv run python -m evals.final test --approved      THE run, about 1.5 hours, with the owner's yes
uv run python -m evals.final report               print the finished test result again

`test` and `report` are about the second test set. `report --set first` shows the opened one.

Both runs need the model server with its image reader. A stopped run continues where it was. While
it runs, it prints counts only.
"""

import argparse
import json
import sys
import time
from collections import Counter
from collections.abc import Callable, Sequence
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date
from pathlib import Path
from statistics import median
from typing import Any

from evals import baselines, freeze, gate, pipeline, run
from evals.freeze import FrozenSet
from evals.images import CACHE, DATA, dev_boxes, image_key, make_pair
from evals.score import METRICS, VERDICTS, Scored, interval
from evals.uncheckable import path as uncheckable
from skywitness import llm
from skywitness import pipeline as steps
from skywitness.version import code_version

Json = dict[str, Any]
Item = tuple[Json, Json]  # a claim with its `type`, and the place that a user would confirm

TEST = freeze.FIRST.results
SETS = {"first": freeze.FIRST, "second": freeze.SECOND}
REHEARSAL = CACHE / "rehearsal"
KINDS = ("wildfire", "water_loss", "forest_loss")
WITH_BASELINES = ("wildfire", "water_loss")
UNCHECKABLE = "uncheckable"
ROUNDS, PAUSE_S = 3, 60
TECHNICAL = {"outcome": "cannot_tell", "reason": "technical_failure", "confidence": None}
GOALS = {
    "macro_f1": (">=", 0.85),
    "wrong_confident": ("<", 0.05),
    "unneeded_cannot_tell": ("<", 0.15),
}


# --- The claims


def set_b(file: Path) -> list[Item]:
    claims = json.loads(file.read_text())
    return [(claim | {"type": UNCHECKABLE}, claim["place"]) for claim in claims]


def test_items(test: FrozenSet = freeze.FIRST) -> list[Item]:
    places = json.loads(test.places.read_text())
    claims = json.loads(test.claims.read_text())
    return [(c, places[c["type"]][c["event"]]) for c in claims] + set_b(test.uncheckable)


def dev_items(events: int | None = None) -> list[Item]:
    """All development claims, or those about the first few events of each type."""
    items = []
    for kind in KINDS:
        places = pipeline.confirmed_places(kind)
        claims = json.loads((DATA / f"claims{pipeline.SUFFIX[kind]}_dev.json").read_text())
        chosen = list(dict.fromkeys(c["event"] for c in claims))[:events]
        items += [(c | {"type": kind}, places[c["event"]]) for c in claims if c["event"] in chosen]
    return items + set_b(uncheckable("dev"))[:: 1 if events is None else 8]


def image_boxes(split: str, test: FrozenSet) -> dict[str, dict[str, list[float]]]:
    """What the vision baseline sees: the mapped area of the fire, or the lake."""
    if split == "dev":
        return {kind: dev_boxes(kind) for kind in WITH_BASELINES}
    if test.events:
        events = json.loads(test.events.read_text())
        fires, lakes = events["fires"], events["reservoirs"]
    else:
        fires, lakes = (freeze.test_part(f) for f in ("fires.json", "reservoirs.json"))
    return {
        "wildfire": {e["code"]: e["bbox"] for e in fires},
        "water_loss": {e["name"]: e["bbox"] for e in lakes},
    }


# --- The run


def collect(jobs: dict[str, Callable[[], Json]], path: Path, at_once: int, label: str) -> Json:
    """Do each job until it has worked once, and never again after that.

    A lost connection is tried again. What is still missing after the last round stops the run, so
    that it can continue later. Names no job, because that would show test claims.
    """
    known = pipeline.load(path)
    for round_ in range(ROUNDS):
        missing = [key for key in jobs if key not in known]
        print(f"{label}: {len(jobs) - len(missing)} of {len(jobs)} done", flush=True)
        if not missing:
            return known
        if round_:
            time.sleep(PAUSE_S)
        failed = Counter()
        with ThreadPoolExecutor(at_once) as pool:
            waiting = {pool.submit(jobs[key]): key for key in missing}
            for future in as_completed(waiting):
                try:
                    known[waiting[future]] = future.result()
                except Exception as error:
                    failed[type(error).__name__] += 1
                    continue
                pipeline.save(path, known)
        if failed:
            print(f"{label}: failed {dict(failed)}", flush=True)
    missing = [key for key in jobs if key not in known]
    if missing:
        sys.exit(f"{label}: {len(missing)} still missing. Start the same command again later.")
    return known


def give_up(jobs: Sequence[str], path: Path) -> None:
    """Count what never worked as `cannot_tell`. The plan says when this is allowed."""
    known = pipeline.load(path)
    missing = [key for key in jobs if key not in known]
    pipeline.save(path, known | {key: {"error": TECHNICAL} for key in missing})
    print(f"gave up on {len(missing)} measurements")


def run_pipeline(items: list[Item], folder: Path, stop_trying: bool = False) -> list[Json]:
    """The final state of each check, in the order of the claims."""
    measured_path = folder / "measured.json"
    with pipeline.recorded_model(record=True, answers=folder / "answers.json"):
        reads = []
        for claim, _ in items:
            reads.append(steps.read_claim(claim["text"], pipeline.TODAY))
        print(f"read {len(reads)} claims", flush=True)
        wanted = {
            pipeline.key_of(read["claim"], place): (read["claim"], place)
            for (_, place), read in zip(items, reads, strict=True)
            if "stop" not in read and "stop" not in steps.gate(read["claim"], place)
        }
        if stop_trying:
            give_up(list(wanted), measured_path)
        jobs = {
            key: lambda claim=claim, place=place: pipeline.measure_place(claim, place, False)
            for key, (claim, place) in wanted.items()
        }
        with pipeline.each_image_once():
            measured = collect(jobs, measured_path, pipeline.AT_ONCE, "measurements")
        return [
            pipeline.check(read, place, measured, "pipeline")
            for (_, place), read in zip(items, reads, strict=True)
        ]


def run_baselines(items: list[Item], split: str, folder: Path, test: FrozenSet) -> dict[str, Json]:
    """What the model says from memory, and from looking at two images. Fires and lakes only."""
    claims = [claim for claim, _ in items if claim["type"] in WITH_BASELINES]
    boxes = image_boxes(split, test)
    pictures = CACHE / f"final_{split}_{folder.parent.name}"  # too large for the repository
    pictures.mkdir(parents=True, exist_ok=True)

    def pair_of(claim: Json) -> Json:
        start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
        box = boxes[claim["type"]][claim["event"]]
        return make_pair(claim["type"], image_key(claim), box, start, end, pictures)

    jobs = {image_key(c): lambda claim=c: pair_of(claim) for c in claims}
    pairs = collect(jobs, folder / "images.json", pipeline.AT_ONCE, "image pairs")

    def ask(system: str, claim: Json) -> Json:
        pair = pairs[image_key(claim)]
        images: list[str] = []
        if system == "vision" and pair["before"] and pair["after"]:
            images = run.load_images(claim, pair, pictures)
        body = run.request_for(system, claim, pair, images)
        if body is None:
            return {"verdict": "cannot_tell", "answer": None}
        reply = llm.send(body)
        return {"verdict": run.read_verdict(reply.text), "answer": reply.text}

    asked = {
        f"{system} {claim['id']}": lambda system=system, claim=claim: ask(system, claim)
        for system in baselines.PROMPTS["wildfire"]
        for claim in claims
    }
    return collect(asked, folder / "baselines.json", 1, "baseline answers")


def result_row(claim: Json, state: Json, others: Json) -> Json:
    end = gate.end_of(state)
    row = {
        **{name: claim[name] for name in ("id", "type", "event", "variant")},
        "group": claim.get("group", claim["event"]),
        "about": claim.get("topic", claim["type"]),
        "want": claim["verdict"],
        "got": end["outcome"],
        "reason": end["reason"],
        "stage": gate.stage(state),
    }
    if "measurement" in state:
        found = state["measurement"]
        row |= {name: found[name] for name in ("best", "low", "high", "unit", "visible_share")}
        row["days"] = [found[name]["day"] for name in ("before", "after")]
        row["claimed"] = claim.get("claimed", claim.get("claimed_ha"))
    if "explanation" in state:
        row["explained_by"] = state["explanation"]["source"]
        row["rejected"] = len(state["explanation"]["rejected"])
    for system in baselines.PROMPTS["wildfire"]:
        if answer := others.get(f"{system} {claim['id']}"):
            row[system] = answer["verdict"]
    return row


def run_all(
    items: list[Item],
    split: str,
    folder: Path,
    stop_trying: bool = False,
    test: FrozenSet = freeze.FIRST,
) -> list[Json]:
    folder.mkdir(parents=True, exist_ok=True)
    states = run_pipeline(items, folder, stop_trying)
    others = run_baselines(items, split, folder, test)
    return [
        result_row(claim, state, others) for (claim, _), state in zip(items, states, strict=True)
    ]


def may_start(approved: bool, folder: Path = TEST, test: FrozenSet = freeze.FIRST) -> None:
    """Refuse a run that would break the plan."""
    if not approved:
        sys.exit("The frozen test runs only once. It needs the owner's yes, then --approved.")
    if (folder / "results.json").exists():
        sys.exit("The frozen test has been run. It is not run again.")
    if wrong := freeze.changed(test):
        sys.exit(f"Changed since the freeze: {', '.join(wrong)}")
    version = code_version()
    if version.endswith("-dirty") or "+" not in version:
        sys.exit("Commit everything first, so that the result belongs to one version.")
    started = folder / "version.json"
    if started.exists():
        if (before := json.loads(started.read_text())["code"]) != version:
            sys.exit(f"This run was started with {before}. Continue it with that version.")
        return
    folder.mkdir(parents=True, exist_ok=True)
    about = {"code": version, "started": date.today().isoformat(), "model": run.MODEL}
    started.write_text(json.dumps(about, indent=1) + "\n")


# --- The report


def scored(rows: Sequence[Json], system: str = "got") -> list[Scored]:
    """Uncheckable claims count under the same event as the other claims about that place."""
    return [
        Scored(f"{r['about']} {r.get('group', r['event'])}", r["want"], r.get(system, system))
        for r in rows
    ]


def cell(rows: Sequence[Scored], metric: str) -> str:
    low, high = interval(rows, METRICS[metric])
    return f"{METRICS[metric](rows):.0%} ({low:.0%} to {high:.0%})"


def table(rows: Sequence[Json], systems: dict[str, str]) -> None:
    print("| Metric | " + " | ".join(systems) + " |\n|---|" + "---|" * len(systems))
    for metric in METRICS:
        cells = [cell(scored(rows, column), metric) for column in systems.values()]
        print(f"| {metric} | " + " | ".join(cells) + " |")


def goals_reached(rows: Sequence[Json]) -> dict[str, bool]:
    values = {name: METRICS[name](scored(rows)) for name in GOALS}
    return {
        name: values[name] >= goal if sign == ">=" else values[name] < goal
        for name, (sign, goal) in GOALS.items()
    }


def reference(row: Json, burnt_ha: dict[str, float]) -> float:
    """The mapped area of a fire. For the others, the rounded size in the true claim."""
    return burnt_ha[row["event"]] if row["type"] == "wildfire" else row["claimed"]


def print_sizes(rows: Sequence[Json]) -> None:
    fires = json.loads((DATA / "fires.json").read_text())
    if freeze.SECOND.events and freeze.SECOND.events.exists():
        fires += json.loads(freeze.SECOND.events.read_text())["fires"]
    burnt_ha = {e["code"]: e["burnt_ha"] for e in fires}
    print("\n## Measured sizes, true claims\n")
    print("| Type | True claims | Measured | Median error | Within 25% |\n|---|---|---|---|---|")
    for name, kinds in (*((k, (k,)) for k in KINDS), ("fires and lakes", WITH_BASELINES)):
        true = [r for r in rows if r["type"] in kinds and r["variant"] == "true"]
        errors = [abs(r["best"] / reference(r, burnt_ha) - 1) for r in true if "best" in r]
        middle = f"{median(errors):.1%}" if errors else ""
        near = sum(e <= 0.25 for e in errors)
        print(f"| {name} | {len(true)} | {len(errors)} | {middle} | {near} of {len(errors)} |")


def print_report(rows: Sequence[Json]) -> None:
    events = len({r.event for r in scored(rows)})
    print(f"# {len(rows)} claims about {events} events\n\nIntervals: 95%, resampled by event.\n")
    simple = {"always contradicted": "contradicted", "always cannot_tell": "cannot_tell"}
    table(rows, {"Skywitness": "got"} | simple)
    print("\nGoals reached:", goals_reached(rows))
    # Forest claims get no verdict on their size, so the main result says little about the rest.
    print("\n## fires and lakes together\n")
    judged = [r for r in rows if r["type"] in WITH_BASELINES]
    table(judged, {"Skywitness": "got", "memory": "memory", "vision": "vision"} | simple)
    for kind in KINDS:
        part = [r for r in rows if r["type"] == kind]
        print(f"\n## {kind}: {len(part)} claims about {len({r['event'] for r in part})} events\n")
        others = {"memory": "memory", "vision": "vision"} if kind in WITH_BASELINES else {}
        table(part, {"Skywitness": "got"} | others | simple)
        print("\n| Claim | Claims | Right | Answers |\n|---|---|---|---|")
        for variant in dict.fromkeys(r["variant"] for r in part):
            group = [r for r in part if r["variant"] == variant]
            hits = sum(r["got"] == r["want"] for r in group)
            given = ", ".join(f"{n} {v}" for v, n in Counter(r["got"] for r in group).items())
            print(f"| {variant} | {len(group)} | {hits} | {given} |")
        reasons = Counter(r["reason"] for r in part if r["got"] != r["want"])
        print("\nReasons where the answer was not the wanted one:", dict(reasons.most_common()))
    part = [r for r in rows if r["type"] == UNCHECKABLE]
    early = sum(r["stage"] in ("reading", "gate") for r in part)
    confident = sum(r["got"] in VERDICTS[:2] for r in part)
    print(f"\n## {UNCHECKABLE}: {len(part)} claims\n")
    print(f"- stopped before any image was searched: {early}")
    print(f"- answers: {dict(Counter(r['got'] for r in part))}, confident verdicts: {confident}")
    print_sizes(rows)
    by = Counter(r["explained_by"] for r in rows if "explained_by" in r)
    print(f"\nExplanations: {dict(by)}, rejected drafts: {sum(r.get('rejected', 0) for r in rows)}")
    wrong = [r for r in rows if r["got"] in VERDICTS[:2] and r["got"] != r["want"]]
    print(f"\nWrong confident verdicts: {len(wrong)}")
    for r in wrong:
        size = f", measured {r['best']:,.0f} {r['unit']}, claimed {r['claimed'] or 'no size'}"
        print(f"- {r['type']}, {r['id']}: {r['got']}, {r['reason']}{size if 'best' in r else ''}")


def recorded_dev() -> list[Json]:
    """The development claims from the recordings of the other evals."""
    rows = []
    for kind in KINDS:
        others: Json = {}
        if kind in WITH_BASELINES:
            for system in run.SYSTEMS:
                for claim, score, _ in run.replay(system, kind):
                    others[f"{system} {claim['id']}"] = {"verdict": score.got}
        for claim, state in pipeline.replay(kind):
            rows.append(result_row(claim | {"type": kind}, state, others))
    for claim, state in gate.run_set_b():
        rows.append(result_row(claim | {"type": UNCHECKABLE}, state, {}))
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("expect", "rehearse", "test", "report"))
    parser.add_argument("--set", choices=SETS, default="second", help="test, report: which one")
    parser.add_argument("--events", type=int, default=2, help="rehearse: events of each type")
    parser.add_argument("--approved", action="store_true", help="test: the owner said yes")
    parser.add_argument("--give-up", action="store_true", help="test: see the plan")
    args = parser.parse_args()
    test = SETS[args.set]
    if args.what == "expect":
        rows = recorded_dev()
    elif args.what == "rehearse":
        rows = run_all(dev_items(args.events), "dev", REHEARSAL)
        (REHEARSAL / "results.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False))
    elif args.what == "test":
        may_start(args.approved, test.results, test)
        rows = run_all(test_items(test), "test", test.results, args.give_up, test)
        (test.results / "results.json").write_text(
            json.dumps(rows, indent=1, ensure_ascii=False) + "\n"
        )
    else:
        rows = json.loads((test.results / "results.json").read_text())
    print_report(rows)


if __name__ == "__main__":
    main()
