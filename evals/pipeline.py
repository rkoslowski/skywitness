"""Run the real steps of the pipeline on development claims, from recorded answers.

uv run python -m evals.pipeline             print each event and what was wrong, no network
uv run python -m evals.pipeline --record    ask the model and read the images where an answer is
                                            missing, about 20 minutes for everything

Only two things differ from a real check. The user is replaced: the place is the one that a user
would confirm, and the dates stay as the model read them. And model answers and measurements come
from evals/data, so that a replay needs no network.
"""

import argparse
import hashlib
import json
import sys
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from dataclasses import asdict
from datetime import date
from pathlib import Path
from statistics import median
from typing import Any

from evals.images import DATA, EVENTS, SUFFIX, dev_boxes
from skywitness import llm, pipeline
from skywitness.imagery.select import NoClearPass
from skywitness.measure import wildfire

Json = dict[str, Any]

TODAY = date(2026, 12, 27)  # fixed, so that a replay does not depend on the day
ANSWERS = DATA / "answers_pipeline_dev.json"
MEASURED = DATA / "measured_pipeline_dev.json"
# The one in use, and the plain index that it replaced, see ADR 0012.
METHODS = {"pipeline": wildfire.METHOD, "pipeline_dnbr": wildfire.DNBR}
AT_ONCE = 10


def load(path: Path) -> Json:
    return json.loads(path.read_text()) if path.exists() else {}


def save(path: Path, records: Json) -> None:
    """One line each, so that a change is easy to see."""
    lines = ",\n".join(
        f" {json.dumps(k)}: {json.dumps(v, ensure_ascii=False)}" for k, v in records.items()
    )
    path.write_text(f"{{\n{lines}\n}}\n")


class Model:
    """Stands in for the model server. Answers from the recording, and asks only if allowed."""

    def __init__(self, record: bool, answers: Path) -> None:
        self.record, self.known, self.used = record, load(answers), {}
        self.answers = answers
        self.real = llm.ask

    def ask(self, system: str, user: str, schema: Json) -> llm.Reply:
        body = json.dumps([system, user, schema], sort_keys=True)
        key = hashlib.sha256(body.encode()).hexdigest()
        if key not in self.known:
            if not self.record:
                sys.exit(
                    "No recorded pipeline answer. A claim, a prompt or a measurement changed. "
                    "Run: python -m evals.pipeline --record"
                )
            reply = self.real(system, user, schema)
            short = {"duration_s": round(reply.duration_s, 2), "timings": {}}
            self.known[key] = asdict(reply) | short
            save(self.answers, self.known)  # each time, so that a stopped run can continue
        self.used[key] = self.known[key]
        return llm.Reply(**self.known[key])


@contextmanager
def recorded_model(record: bool = False, answers: Path = ANSWERS) -> Iterator[Model]:
    model = Model(record, answers)
    llm.ask = model.ask
    try:
        yield model
    finally:
        llm.ask = model.real


def confirmed_places(kind: str) -> dict[str, Json]:
    """What a user would confirm: the saved search result, or the lake on the map."""
    if kind == "wildfire":
        places = json.loads((DATA / "places_dev.json").read_text())
        return {
            event: {"bbox": p["bbox"], "kind": "place", "source": p["source"] or "user"}
            for event, p in places.items()
        }
    return {
        name: {"bbox": bbox, "kind": "reservoir", "source": "map"}
        for name, bbox in dev_boxes(kind).items()
    }


def key_of(claim: Json, place: Json) -> str:
    """Claims about the same place and period share a measurement."""
    names = ("type", "start", "end", "claimed_unit")
    return " ".join([*(claim[n] for n in names), *map(str, place["bbox"])])


def measure_place(claim: Json, place: Json) -> Json:
    try:
        images = pipeline.find_images(claim, place)
    except NoClearPass as error:
        return {"error": pipeline.no_image(error)["stop"]}
    methods = METHODS if claim["type"] == "wildfire" else {"pipeline": wildfire.METHOD}
    return {name: pipeline.measure_change(claim, images, m)[0] for name, m in methods.items()}


def read_all(kind: str) -> list[tuple[Json, Json]]:
    """Each claim with what the pipeline read in it."""
    claims = json.loads((DATA / f"claims{SUFFIX[kind]}_dev.json").read_text())
    return [(claim, pipeline.read_claim(claim["text"], TODAY)) for claim in claims]


def check(read: Json, place: Json, measured: Json, name: str) -> Json:
    """One claim from the reading to the end, as graph.py does it."""
    state = dict(read)
    if "stop" not in state:
        state |= pipeline.gate(state["claim"], place)
    if "stop" not in state:
        state["images_searched"] = True
        found = measured[key_of(state["claim"], place)]
        if "error" in found:
            state["stop"] = found["error"]
        else:
            state["measurement"] = found[name]
            state |= pipeline.judge(state["claim"], state["measurement"])
            if name == "pipeline":
                state |= pipeline.word(state["claim"], state["verdict"], state["measurement"])
    return state


def replay(kind: str, name: str = "pipeline") -> list[tuple[Json, Json]]:
    """Every development claim with the final state of its check."""
    places, measured = confirmed_places(kind), load(MEASURED)
    with recorded_model():
        return [(c, check(r, places[c["event"]], measured, name)) for c, r in read_all(kind)]


def record() -> None:
    with recorded_model(record=True) as model:
        reads = {kind: read_all(kind) for kind in SUFFIX}
        wanted = {}
        for kind, rows in reads.items():
            places = confirmed_places(kind)
            for claim, read in rows:
                if "stop" not in read:
                    place = places[claim["event"]]
                    wanted[key_of(read["claim"], place)] = (read["claim"], place)
        known = load(MEASURED)
        missing = [key for key in wanted if key not in known]
        print(len(wanted), "measurements,", len(missing), "missing", flush=True)
        with ThreadPoolExecutor(AT_ONCE) as pool:
            for key, found in zip(
                missing, pool.map(lambda k: measure_place(*wanted[k]), missing), strict=True
            ):
                known[key] = found
                save(MEASURED, known)
        measured = {key: known[key] for key in wanted}
        save(MEASURED, measured)
        print("measured, now the explanations", flush=True)
        for kind, rows in reads.items():
            places = confirmed_places(kind)
            for claim, read in rows:
                check(read, places[claim["event"]], measured, "pipeline")
        save(ANSWERS, model.used)
        print(len(model.used), "model answers recorded")


def real_change(kind: str, unit: str) -> dict[str, float]:
    """The reference value of each development event."""
    file, name = EVENTS[kind]
    field = "burnt_ha" if kind == "wildfire" else f"loss_{unit}"
    events = json.loads((DATA / file).read_text())
    return {e[name]: e[field] for e in events if e["split"] == "dev"}


def print_events(kind: str, name: str) -> None:
    print(f"\n## {kind}, {name}\n")
    print("| Event | Real | Measured | Low to high | Unit | Error | Visible | True claim | Why |")
    print("|---|---|---|---|---|---|---|---|---|")
    errors, misses, wording = [], [], Counter()
    for claim, state in replay(kind, name):
        end = state.get("stop") or state["verdict"]
        if end["outcome"] != claim["verdict"]:
            misses.append(f"- {claim['id']}: {end['outcome']}, {end['reason']}")
        if "explanation" in state:
            wording[state["explanation"]["source"]] += 1
            for problem in state["explanation"]["rejected"]:
                wording[problem.split(" ")[0]] += 1
        if claim["variant"] != "true":
            continue
        verdict = f"{end['outcome']} | {end['reason']} |"
        if "measurement" not in state:
            print(f"| {claim['event']} | | | | | | | {verdict}")
            continue
        found = state["measurement"]
        real = real_change(kind, found["unit"])[claim["event"]]
        errors.append(abs(found["best"] / real - 1))
        print(
            f"| {claim['event']} | {real:,.0f} | {found['best']:,.0f} "
            f"| {found['low']:,.0f} to {found['high']:,.0f} | {found['unit']} "
            f"| {found['best'] / real - 1:+.0%} | {found['visible_share']:.0%} | {verdict}"
        )
    within = sum(e <= 0.25 for e in errors)
    print(f"\nMedian error {median(errors):.1%}, within 25%: {within} of {len(errors)}")
    print("Not as wanted:", *misses, sep="\n")
    if wording:
        print("Explanations:", dict(wording))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", action="store_true")
    if parser.parse_args().record:
        record()
        return
    for name in METHODS:
        print_events("wildfire", name)
    print_events("water_loss", "pipeline")


if __name__ == "__main__":
    main()
