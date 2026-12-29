"""Put the claims into one file that others can use, and score their answers.

uv run python -m evals.benchmark write              write benchmark/claims.jsonl
uv run python -m evals.benchmark score ANSWERS      ANSWERS has one line per claim:
                                                    {"id": "...", "verdict": "cannot_tell"}

Boxes of places come partly from OpenStreetMap, whose licence does not fit CC BY 4.0. So they are
left out, and only the boxes of the fire maps are kept. The second test set stays out until it has
been run.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from evals.freeze import DATA, FIRST
from evals.score import METRICS, VERDICTS, Scored, interval

Json = dict[str, Any]
OUTPUT = Path(__file__).parent.parent / "benchmark" / "claims.jsonl"

SOURCES = {
    "wildfire": "Copernicus Emergency Management Service",
    "water_loss": "EC JRC/Google, Global Surface Water 1.5",
    "forest_loss": "Hansen/UMD/Google/USGS/NASA, Global Forest Change 1.13",
}
DEVELOPMENT = {
    "wildfire": "claims_dev.json",
    "water_loss": "claims_water_dev.json",
    "forest_loss": "claims_forest_dev.json",
}


def load(path: Path) -> Any:
    return json.loads(path.read_text())


def generated(claim: Json, kind: str, split: str, fires: dict[str, Json]) -> Json:
    row = {
        "id": f"{split}/{kind}/{claim['id']}",
        "set": "generated",
        "split": split,
        "type": kind,
        "text": claim["text"],
        "label": claim["verdict"],
        "start": claim["start"],
        "end": claim["end"],
        "claimed": claim.get("claimed", claim.get("claimed_ha")),
        "unit": claim.get("unit", "ha"),
        "event": claim["event"],
        "variant": claim["variant"],
        "reference": SOURCES[kind],
    }
    if fire := fires.get(claim["event"]):
        row |= {name: fire[name] for name in ("burnt_ha", "map_day", "bbox")}
    return row


def uncheckable(claim: Json, split: str) -> Json:
    return {
        "id": f"{split}/uncheckable/{claim['id']}",
        "set": "uncheckable",
        "split": split,
        "type": claim["topic"],
        "text": claim["text"],
        "label": claim["verdict"],
        "start": claim["start"],
        "end": claim["end"],
        "event": claim["event"],
        "variant": claim["variant"],
    }


def published(claim: Json) -> Json:
    names = ("claimed_by", "fact_check", "publisher", "published", "publisher_says", "label_reason")
    return {
        "id": f"published/{claim['id']}",
        "set": "published",
        "split": "published",
        "type": claim["expected_type"],
        "text": claim["text"],
        "label": claim["label"],
        "event": claim["id"],
        **{name: claim[name] for name in names if name in claim},
    }


def rows() -> list[Json]:
    fires = {fire["code"]: fire for fire in load(DATA / "fires.json")}
    found = [
        generated(claim, kind, "development", fires)
        for kind, file in DEVELOPMENT.items()
        for claim in load(DATA / file)
    ]
    found += [generated(c, c["type"], "opened_test", fires) for c in load(FIRST.claims)]
    found += [uncheckable(c, "development") for c in load(DATA / "claims_uncheckable_dev.json")]
    found += [uncheckable(c, "opened_test") for c in load(FIRST.uncheckable)]
    return found + [published(c) for c in load(DATA / "claims_real.json")]


def as_lines(claims: list[Json]) -> str:
    return "".join(json.dumps(claim, ensure_ascii=False) + "\n" for claim in claims)


def score(claims: list[Json], answers: dict[str, str]) -> dict[str, list[Scored]]:
    """By set and type. A claim without an answer counts as `cannot_tell`."""
    if unknown := set(answers) - {claim["id"] for claim in claims}:
        raise ValueError(f"no such claim: {sorted(unknown)[0]}")
    groups: dict[str, list[Scored]] = {}
    for claim in claims:
        if claim["label"] not in VERDICTS:
            continue
        got = answers.get(claim["id"], "cannot_tell")
        one = Scored(f"{claim['type']} {claim['event']}", claim["label"], got)
        for name in (f"{claim['split']}, all", f"{claim['split']}, {claim['set']} {claim['type']}"):
            groups.setdefault(name, []).append(one)
    return groups


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("what", choices=("write", "score"))
    parser.add_argument("answers", type=Path, nargs="?")
    args = parser.parse_args()
    if args.what == "write":
        OUTPUT.write_text(as_lines(rows()))
        print(len(rows()), "claims in", OUTPUT.name)
        return
    if args.answers is None:
        sys.exit("Name the file with the answers.")
    given = [json.loads(line) for line in args.answers.read_text().splitlines() if line.strip()]
    groups = score(rows(), {a["id"]: a["verdict"] for a in given})
    print("| Claims | Number | " + " | ".join(METRICS) + " |\n|---|---|" + "---|" * len(METRICS))
    for name, part in groups.items():
        cells = []
        for metric in METRICS.values():
            low, high = interval(part, metric)
            cells.append(f"{metric(part):.0%} ({low:.0%} to {high:.0%})")
        print(f"| {name} | {len(part)} | " + " | ".join(cells) + " |")


if __name__ == "__main__":
    main()
