"""Run the evals on development claims.

uv run python -m evals.run                    replay recorded answers, print scores, and fail if
                                              an answer is missing or a score got worse
uv run python -m evals.run --record vision    ask the model for missing answers first
uv run python -m evals.run --accept           store the current scores as the ones to keep
"""

import argparse
import base64
import hashlib
import json
import sys
from pathlib import Path
from typing import Any

from evals.baselines import (
    MEMORY_SYSTEM,
    SCHEMA,
    VISION_SYSTEM,
    memory_question,
    vision_question,
)
from evals.images import CACHE, image_key
from evals.score import METRICS, Scored, interval
from skywitness import llm

HERE = Path(__file__).parent
DATA = HERE / "data"
EXPECTED = DATA / "expected_dev.json"
SYSTEMS = ("memory", "vision")
MODEL = "gemma-4-E4B-it-Q4_0"
IMAGE_TOKENS = 1120  # set in llm_server.sh, the most detail that this model supports
MODEL_KNOWS_UNTIL = "2025-01"  # training data cutoff on the model card
HIGHER_IS_BETTER = {"macro_f1", "right"}

Json = dict[str, Any]


def request_for(system: str, claim: Json, pair: Json, images: list[str]) -> Json | None:
    """The full request, or None if there is no clear image to show."""
    if system == "memory":
        return llm.build_request(MODEL, MEMORY_SYSTEM, memory_question(claim), SCHEMA)
    if not (pair["before"] and pair["after"]):
        return None
    return llm.build_request(MODEL, VISION_SYSTEM, vision_question(claim, pair), SCHEMA, images)


def fingerprint(system: str, claim: Json, pair: Json) -> str | None:
    """Changes with the model name, prompt, settings, claim or images."""
    checksums = [pair[n]["sha256"] for n in ("before", "after") if pair[n]]
    body = request_for(system, claim, pair, checksums)
    if body is None:
        return None
    if system == "vision":
        body["image_tokens"] = IMAGE_TOKENS
    return hashlib.sha256(json.dumps(body, sort_keys=True).encode()).hexdigest()


def load_images(claim: Json, pair: Json) -> list[str]:
    urls = []
    for name in ("before", "after"):
        jpeg = (CACHE / f"{image_key(claim)}_{name}.jpg").read_bytes()
        if hashlib.sha256(jpeg).hexdigest() != pair[name]["sha256"]:
            raise ValueError(f"{image_key(claim)}_{name}.jpg differs from images_dev.json")
        urls.append("data:image/jpeg;base64," + base64.b64encode(jpeg).decode())
    return urls


def recording_path(system: str) -> Path:
    return DATA / f"answers_{system}_dev.json"


def read_recording(system: str) -> Json:
    path = recording_path(system)
    return json.loads(path.read_text()) if path.exists() else {}


def record(system: str, claims: list[Json], pairs: Json, limit: int | None) -> None:
    known = read_recording(system)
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
            recording_path(system).write_text(text + "\n")
    if limit is None:
        recording_path(system).write_text(json.dumps(kept, indent=1, ensure_ascii=False) + "\n")


def read_verdict(answer: str) -> str:
    """An answer that was cut off or is not JSON counts as `cannot_tell`."""
    try:
        return json.loads(answer)["verdict"]
    except (json.JSONDecodeError, KeyError):
        return "cannot_tell"


def replay(system: str, claims: list[Json], pairs: Json) -> list[tuple[Json, Scored, Json]]:
    recording = read_recording(system)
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


def report(results: dict[str, list[tuple[Json, Scored, Json]]]) -> dict[str, dict[str, float]]:
    scores: dict[str, dict[str, float]] = {}
    claims = len(next(iter(results.values())))
    events = len({s.event for _, s, _ in next(iter(results.values()))})
    print(f"{claims} claims about {events} fires. Intervals: 95%, resampled by fire.\n")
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
    # The year of the real fire, not the claimed one.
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
        print(f"- {system}: {counts}. Median {times[len(times) // 2]} s per claim.")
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
    claims = json.loads((DATA / "claims_dev.json").read_text())
    pairs = json.loads((DATA / "images_dev.json").read_text())
    if args.record:
        record(args.record, claims, pairs, args.limit)
        return
    scores = report({system: replay(system, claims, pairs) for system in SYSTEMS})
    if args.accept:
        EXPECTED.write_text(json.dumps(scores, indent=1) + "\n")
    elif got_worse(scores, json.loads(EXPECTED.read_text())):
        sys.exit(1)


if __name__ == "__main__":
    main()
