"""Compare how fast and how well a model reads claims.

Start a llama.cpp server first, then: uv run python -m evals.parsing.run round2 NAME
Writes evals/parsing/results/round2/NAME.json.
"""

import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import Any

from skywitness import llm
from skywitness.claims.parse import SCHEMA, SYSTEM, ParsedClaim, read_answer

HERE = Path(__file__).parent


def wrong_fields(want: dict[str, Any], got: ParsedClaim) -> list[str]:
    """Fields that differ. Uncheckable claims list only their type, so only that counts."""
    answer = json.loads(json.dumps(asdict(got), default=str))
    wrong = []
    for name, value in want.items():
        if name == "place":
            right = value.casefold() in (answer["place"] or "").casefold()
        else:
            right = answer[name] == value
        if not right:
            wrong.append(name)
    return wrong


def run_one(claim: dict[str, Any], language: str) -> dict[str, Any]:
    reply = llm.ask(SYSTEM, claim[language], SCHEMA)
    try:
        wrong = wrong_fields(claim["want"], read_answer(reply.text, claim[language]))
    except ValueError as error:
        wrong = [f"unusable: {error}"]
    return {
        "id": claim["id"],
        "language": language,
        "wrong": wrong,
        "answer": reply.text,
        "duration_s": round(reply.duration_s, 2),
        "output_tokens": reply.output_tokens,
        "read_tokens": reply.timings.get("prompt_n"),
        "read_per_s": reply.timings.get("prompt_per_second"),
        "write_per_s": reply.timings.get("predicted_per_second"),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("round", choices=["round1", "round2"], help="which set of claims")
    parser.add_argument("name", help="name for the result file")
    parser.add_argument("--languages", nargs="+", choices=["en", "de"], default=["en"])
    parser.add_argument("--limit", type=int, help="only the first claims, for a quick look")
    args = parser.parse_args()
    claims = json.loads((HERE / f"claims_{args.round}.json").read_text())[: args.limit]
    # The first request also reads the instructions, so it is reported on its own.
    first = llm.ask(SYSTEM, "Nothing happened.", SCHEMA)
    results = [run_one(claim, language) for language in args.languages for claim in claims]
    record = {
        "model": args.name,
        "first_request_s": round(first.duration_s, 2),
        "first_read_tokens": first.timings.get("prompt_n"),
        "first_read_per_s": first.timings.get("prompt_per_second"),
        "results": results,
    }
    folder = HERE / "results" / args.round
    folder.mkdir(parents=True, exist_ok=True)
    (folder / f"{args.name}.json").write_text(
        json.dumps(record, indent=1, ensure_ascii=False) + "\n"
    )
    for language in args.languages:
        mine = [r for r in results if r["language"] == language]
        times = sorted(r["duration_s"] for r in mine)
        right = sum(not r["wrong"] for r in mine)
        print(
            f"{args.name} {language}: {right}/{len(mine)} right, median {times[len(times) // 2]} s"
        )
        for r in mine:
            if r["wrong"]:
                print("  ", r["id"], r["wrong"], r["answer"].replace("\n", " "))


if __name__ == "__main__":
    main()
