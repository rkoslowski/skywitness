"""Score the checkability gate on its own, without the verdicts.

uv run python -m evals.gate             print the scores from recorded answers, no network
uv run python -m evals.gate --record    ask the model and read the images where an answer is missing

Two questions: does it stop the uncheckable claims of Set B, and does it let the checkable
development claims through? Only the development half of Set B is ever read here.
"""

import argparse
import json
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from evals import pipeline
from evals.images import DATA
from evals.score import CONFIDENT, Scored, interval, right
from evals.uncheckable import path
from skywitness import pipeline as steps

Json = dict[str, Any]

ANSWERS = DATA / "answers_uncheckable_dev.json"
MEASURED = DATA / "measured_uncheckable_dev.json"
CHECKABLE = ("wildfire", "water_loss", "forest_loss")


def stage(state: Json) -> str:
    """Where a check ended: at reading, at the gate, at the image search, or with a verdict."""
    if "verdict" in state:
        return "verdict"
    if "claim" not in state:
        return "reading"
    return "images" if state.get("images_searched") else "gate"


def end_of(state: Json) -> Json:
    return state.get("stop") or state["verdict"]


def run_set_b(record: bool = False) -> list[tuple[Json, Json]]:
    claims = json.loads(path("dev").read_text())
    measured = pipeline.load(MEASURED)
    with pipeline.recorded_model(record, ANSWERS) as model:
        reads = [steps.read_claim(claim["text"], pipeline.TODAY) for claim in claims]
        if record:
            measured = measure_missing(claims, reads, measured)
        rows = [
            (claim, pipeline.check(read, claim["place"], measured, "pipeline"))
            for claim, read in zip(claims, reads, strict=True)
        ]
        if record:
            pipeline.save(ANSWERS, model.used)
    return rows


def measure_missing(claims: list[Json], reads: list[Json], known: Json) -> Json:
    """Measure what passed the gate, and keep only what is still needed."""
    wanted = {
        pipeline.key_of(read["claim"], claim["place"]): (read["claim"], claim["place"])
        for claim, read in zip(claims, reads, strict=True)
        if "stop" not in read and not steps.gate(read["claim"], claim["place"])
    }
    missing = [key for key in wanted if key not in known]
    print(len(wanted), "passed the gate,", len(missing), "to measure", flush=True)
    with ThreadPoolExecutor(pipeline.AT_ONCE) as pool:
        found = pool.map(lambda key: pipeline.measure_place(*wanted[key]), missing)
        for key, measurement in zip(missing, found, strict=True):
            known[key] = measurement
            pipeline.save(MEASURED, known)
    measured = {key: known[key] for key in wanted}
    pipeline.save(MEASURED, measured)
    return measured


def _share(rows: Sequence[Scored]) -> str:
    low, high = interval(rows, right)
    hits = sum(r.want == r.got for r in rows)
    return f"{hits} of {len(rows)} ({low:.0%} to {high:.0%})"


def report(details: bool = False) -> dict[str, float]:
    rows = run_set_b()
    stopped, misses = [], []
    print(
        "## Checkability gate\n\nStopped before any image was searched. Intervals: 95%, by event."
    )
    print("\n| Kind | Claims | At reading | At the gate | Right reason | At the images | Verdict |")
    print("|---|---|---|---|---|---|---|")
    for kind in dict.fromkeys(c["variant"] for c, _ in rows):
        ends = [(c, s, stage(s), end_of(s)) for c, s in rows if c["variant"] == kind]
        counts = [sum(e[2] == at for e in ends) for at in ("reading", "gate", "images", "verdict")]
        early = [e for e in ends if e[2] in ("reading", "gate")]
        good = sum(e[3]["reason"] == kind for e in early)
        print(
            f"| {kind} | {len(ends)} | {counts[0]} | {counts[1]} | {good} of {len(early)} "
            f"| {counts[2]} | {counts[3]} |"
        )
        for claim, _, at, end in ends:
            early_stop = at in ("reading", "gate")
            stopped.append(Scored(claim["event"], "stop", "stop" if early_stop else "go"))
            if not early_stop or end["reason"] != kind:
                misses.append(f"- {claim['id']}: {at}, {end['outcome']}, {end['reason']}")
                misses.append(f"  {claim['text']}")
    passed = []
    for topic in CHECKABLE:
        for claim, state in pipeline.replay(topic):
            early_stop = stage(state) in ("reading", "gate")
            passed.append(Scored(claim["event"], "go", "stop" if early_stop else "go"))
            if early_stop:
                misses.append(f"- {claim['id']}: stopped by mistake, {state['stop']['reason']}")
    wrong = [c["id"] for c, s in rows if end_of(s)["outcome"] in CONFIDENT]
    print(f"\n- Uncheckable claims stopped early: {_share(stopped)}")
    print(f"- Checkable claims let through: {_share(passed)}")
    print(f"- Confident verdicts on uncheckable claims: {len(wrong)} of {len(rows)}")
    if details:
        print("\nNot stopped early, or for another reason:", *misses, sep="\n")
    return {
        "stopped": round(right(stopped), 4),
        "let_through": round(right(passed), 4),
        "confident_verdicts": round(len(wrong) / len(rows), 4),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    if parser.parse_args().record:
        run_set_b(record=True)
    report(details=True)


if __name__ == "__main__":
    main()
