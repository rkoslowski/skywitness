"""Run the evals on development claims, and score the checkability gate.

uv run python -m evals.run                    replay recorded answers, print scores, and fail if
                                              an answer is missing or a score got worse
uv run python -m evals.run --record vision    ask the model for missing answers first
uv run python -m evals.pipeline --record      the same for the pipeline
uv run python -m evals.run --accept           store the current scores as the ones to keep
"""

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from evals import attacks, gate, pipeline
from evals.baselines import PROMPTS, SCHEMA, memory_question, vision_question
from evals.images import CACHE, SUFFIX, image_key
from evals.score import METRICS, Scored, interval
from skywitness import llm

HERE = Path(__file__).parent
DATA = HERE / "data"
EXPECTED = DATA / "expected_dev.json"
SYSTEMS = ("memory", "vision")  # the baselines that need a recording
KINDS = tuple(SUFFIX)
EVENT_NAMES = {"wildfire": "fires", "water_loss": "reservoirs", "forest_loss": "forest places"}
MODEL = "gemma-4-E4B-it-Q4_0"
IMAGE_TOKENS = 1120  # set in llm_server.sh, the most detail that this model supports
MODEL_KNOWS_UNTIL = "2025-01"  # training data cutoff on the model card
HIGHER_IS_BETTER = {"macro_f1", "right", "stopped", "let_through"}

Json = dict[str, Any]
Row = tuple[Json, Scored, Json]  # the claim, its score and the recorded answer


def kind_of(claim: Json) -> str:
    return "water_loss" if "unit" in claim else "wildfire"


def request_for(system: str, claim: Json, pair: Json, images: list[str]) -> Json | None:
    """The full request, or None if there is no clear image to show."""
    prompt = PROMPTS[kind_of(claim)][system]
    if system == "memory":
        return llm.build_request(MODEL, prompt, memory_question(claim), SCHEMA)
    if not (pair["before"] and pair["after"]):
        return None
    return llm.build_request(MODEL, prompt, vision_question(claim, pair), SCHEMA, images)


def fingerprint(system: str, claim: Json, pair: Json) -> str | None:
    """Changes with the model name, prompt, settings, claim or images."""
    checksums = [pair[n]["sha256"] for n in ("before", "after") if pair[n]]
    body = request_for(system, claim, pair, checksums)
    if body is None:
        return None
    if system == "vision":
        body["image_tokens"] = IMAGE_TOKENS
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def load_images(claim: Json, pair: Json, folder: Path = CACHE) -> list[str]:
    urls = []
    for name in ("before", "after"):
        jpeg = (folder / f"{image_key(claim)}_{name}.jpg").read_bytes()
        if hashlib.sha256(jpeg).hexdigest() != pair[name]["sha256"]:
            raise ValueError(f"{image_key(claim)}_{name}.jpg differs from images_dev.json")
        urls.append("data:image/jpeg;base64," + base64.b64encode(jpeg).decode())
    return urls


def recording_path(system: str, kind: str) -> Path:
    return DATA / f"answers_{system}{SUFFIX[kind]}_dev.json"


def read_recording(system: str, kind: str) -> Json:
    path = recording_path(system, kind)
    return json.loads(path.read_text()) if path.exists() else {}


def record(system: str, kind: str, limit: int | None) -> None:
    claims, pairs = load(kind)
    path = recording_path(system, kind)
    known = read_recording(system, kind)
    kept: Json = {}
    asked = 0
    for claim in claims:
        pair = pairs[image_key(claim)]
        key = fingerprint(system, claim, pair)
        if key is None:
            continue
        if key in known:
            kept[key] = known[key]
        elif limit is None or asked < limit:
            images = load_images(claim, pair) if system == "vision" else []
            body = request_for(system, claim, pair, images)
            assert body is not None
            reply = llm.send(body)
            asked += 1
            kept[key] = {
                "claim": claim["id"],
                "answer": reply.text,
                "duration_s": round(reply.duration_s, 2),
                "prompt_tokens": reply.prompt_tokens,
                "output_tokens": reply.output_tokens,
            }
            # Saved each time, so that a stopped run can continue.
            text = json.dumps(known | kept, indent=1, ensure_ascii=False)
            path.write_text(text + "\n")
    if limit is None:
        path.write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n")


def read_verdict(answer: str) -> str:
    """An answer that was cut off or is not JSON counts as `cannot_tell`."""
    try:
        return json.loads(answer)["verdict"]
    except (json.JSONDecodeError, KeyError):
        return "cannot_tell"


def load(kind: str) -> tuple[list[Json], Json]:
    names = (f"{name}{SUFFIX[kind]}_dev.json" for name in ("claims", "images"))
    claims, pairs = (json.loads((DATA / name).read_text()) for name in names)
    return claims, pairs


def replay_pipeline(name: str, kind: str) -> list[Row]:
    rows = []
    for claim, state in pipeline.replay(kind, name):
        got = (state.get("stop") or state["verdict"])["outcome"]
        rows.append((claim, Scored(claim["event"], claim["verdict"], got), {}))
    return rows


def replay(system: str, kind: str) -> list[Row]:
    claims, pairs = load(kind)
    recording = read_recording(system, kind)
    rows = []
    for claim in claims:
        key = fingerprint(system, claim, pairs[image_key(claim)])
        if key is None:
            entry, got = {}, "cannot_tell"
        elif key in recording:
            entry = recording[key]
            got = read_verdict(entry["answer"])
        else:
            sys.exit(
                f"No recorded {system} answer for {claim['id']}. The claim, prompt, model or "
                f"images changed. Run: python -m evals.run --record {system}"
            )
        rows.append((claim, Scored(claim["event"], claim["verdict"], got), entry))
    return rows


def share(rows: list[Scored]) -> str:
    return f"{sum(r.want == r.got for r in rows)} of {len(rows)}"


def report(kind: str, results: dict[str, list[Row]]) -> dict[str, dict[str, float]]:
    scores: dict[str, dict[str, float]] = {}
    claims = len(next(iter(results.values())))
    events = len({s.event for _, s, _ in next(iter(results.values()))})
    print(
        f"{claims} claims about {events} {EVENT_NAMES[kind]}. Intervals: 95%, resampled by event.\n"
    )
    print("| Metric | " + " | ".join(results) + " |\n|---|" + "---|" * len(results))
    for name, metric in METRICS.items():
        cells = []
        for system, rows in results.items():
            scored = [s for _, s, _ in rows]
            low, high = interval(scored, metric)
            scores.setdefault(system, {})[name] = round(metric(scored), 4)
            cells.append(f"{metric(scored):.0%} ({low:.0%} to {high:.0%})")
        print(f"| {name} | " + " | ".join(cells) + " |")
    print("\nRight answers by group:\n\n| Group | " + " | ".join(results) + " |")
    print("|---|" + "---|" * len(results))
    first = [c for c, _, _ in next(iter(results.values()))]
    groups = {
        v: {c["id"] for c in first if c["variant"] == v}
        for v in dict.fromkeys(c["variant"] for c in first)
    }
    if kind == "wildfire":
        # The year of the real fire, not the claimed one. All reservoirs changed before the cutoff.
        known = {
            e["code"]: e["start"][:7] <= MODEL_KNOWS_UNTIL
            for e in json.loads((DATA / "fires.json").read_text())
        }
        groups["fire before training cutoff"] = {c["id"] for c in first if known[c["event"]]}
        groups["fire after training cutoff"] = {c["id"] for c in first if not known[c["event"]]}
    for group, ids in groups.items():
        cells = [share([s for c, s, _ in rows if c["id"] in ids]) for rows in results.values()]
        print(f"| {group} | " + " | ".join(cells) + " |")
    print("\nAnswers given:")
    for system, rows in results.items():
        given = [s.got for _, s, _ in rows]
        times = sorted(e["duration_s"] for _, _, e in rows if e)
        counts = ", ".join(f"{given.count(v)} {v}" for v in dict.fromkeys(given))
        seconds = f" Median {times[len(times) // 2]} s per claim." if times else ""
        print(f"- {system}: {counts}.{seconds}")
    return scores


def got_worse(scores: dict[str, dict[str, float]], expected: dict[str, dict[str, float]]) -> bool:
    worse = False
    for system, metrics in expected.items():
        for name, old in metrics.items():
            new = scores[system][name]
            if (new < old) if name in HIGHER_IS_BETTER else (new > old):
                print(f"WORSE: {system} {name} went from {old} to {new}")
                worse = True
    return worse


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--record", choices=SYSTEMS)
    parser.add_argument("--limit", type=int, help="with --record: ask at most this many")
    parser.add_argument("--accept", action="store_true")
    args = parser.parse_args()
    if args.record:
        for kind in KINDS:
            record(args.record, kind, args.limit)
        return
    scores = {}
    for kind in KINDS:
        print(f"\n## {kind}\n")
        results = {system: replay(system, kind) for system in SYSTEMS}
        rows = results["memory"]
        results["always_contradicted"] = [
            (c, Scored(s.event, s.want, "contradicted"), {}) for c, s, _ in rows
        ]
        results["pipeline"] = replay_pipeline("pipeline", kind)
        if kind == "wildfire":
            results["pipeline_dnbr"] = replay_pipeline("pipeline_dnbr", kind)
        scores[kind] = report(kind, results)
    print("\n## forest_loss\n")
    rows = replay_pipeline("pipeline", "forest_loss")
    always = [(c, Scored(s.event, s.want, "contradicted"), {}) for c, s, _ in rows]
    results = {"always_contradicted": always, "pipeline": rows}
    scores["forest_loss"] = report("forest_loss", results)
    print()
    scores["gate"] = {"gate": gate.report()}
    scores["attacks"] = attacks.report()
    if args.accept:
        EXPECTED.write_text(json.dumps(scores, indent=1) + "\n")
        return
    expected = json.loads(EXPECTED.read_text())
    if any([got_worse(scores[kind], expected[kind]) for kind in expected]):
        sys.exit(1)


if __name__ == "__main__":
    main()
