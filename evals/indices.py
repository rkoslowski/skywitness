"""Test burn indices that allow for sparse vegetation, on development fires.

uv run python -m evals.indices     uses the stored measurements of evals.areas, no network

Each fire is judged with thresholds that were chosen without it.
"""

import json
from math import log
from statistics import mean, median

from evals.areas import DATA, DATE_RULES, INDEX_STEPS, MEASURED, Json, dev_fires
from skywitness.measure.wildfire import BURNT_DNBR, LOOSE_DNBR, LOW_DNBR
from skywitness.verdict.rules import MIN_CHANGE_HA, Measured, decide

NOW = (round(BURNT_DNBR * 100), round(LOW_DNBR * 100), round(LOOSE_DNBR * 100))
ALLOWED_MISSES = 1  # one odd fire should not set a bound

Thresholds = tuple[int, int, int]  # main, low, high, in hundredths


def measured_at(record: Json, index: str, thresholds: Thresholds) -> Measured:
    visible = record["visible_ha_by"][index]
    share = record["visible_share"]
    main, low, high = (visible[str(t)] for t in thresholds)
    return Measured(main / share, low, high / share, share)


def choose(records: list[Json], index: str, ems: dict[str, float]) -> Thresholds:
    """Main: smallest mean error, too much and too little counted alike. Low and high: as close
    to it as possible while the EMS value stays inside for all but one measurement."""
    steps = INDEX_STEPS[index]

    def error(step: int) -> float:
        areas = [(r, r["visible_ha_by"][index][str(step)] / r["visible_share"]) for r in records]
        return mean(abs(log(max(area, 0.1) / ems[r["event"]])) for r, area in areas)

    def misses(step: int, side: str) -> int:
        found = [(ems[r["event"]], measured_at(r, index, (step, step, step))) for r in records]
        return sum(m.low > e if side == "low" else m.high < e for e, m in found)

    main = min(steps, key=error)
    lows = [s for s in steps if s >= main and misses(s, "low") <= ALLOWED_MISSES]
    highs = [s for s in steps if s <= main and misses(s, "high") <= ALLOWED_MISSES]
    return main, min(lows, default=steps[-1]), max(highs, default=steps[0])


def main() -> None:
    ems = {f["code"]: f["burnt_ha"] for f in dev_fires()}
    records = [r for r in json.loads(MEASURED.read_text())["fires"] if "error" not in r]
    claims = json.loads((DATA / "claims_dev.json").read_text())
    print(
        "| Method | Dates | Median error | Mean error | Largest | Within 25% | In range ",
        end="",
    )
    print("| True right | False areas right | Wrong |\n|---|---|---|---|---|---|---|---|---|---|")
    chosen: dict[str, Thresholds] = {}
    notes: list[str] = []
    for method in ("now", *INDEX_STEPS):
        index = "dnbr" if method == "now" else method
        without = {
            event: NOW
            if method == "now"
            else choose([r for r in records if r["event"] != event], index, ems)
            for event in ems
        }
        chosen[method] = NOW if method == "now" else choose(records, index, ems)
        for rule in DATE_RULES:
            errors, inside, right, wrong = [], 0, {True: 0, False: 0}, 0
            asked = {True: 0, False: 0}
            for r in (r for r in records if r["dates"] == rule):
                event = r["event"]
                m = measured_at(r, index, without[event])
                errors.append(abs(m.best / ems[event] - 1))
                inside += m.low <= ems[event] <= m.high
                for c in claims:
                    if c["event"] != event or c["variant"] == "wrong_date":
                        continue
                    true = c["variant"] == "true"
                    got = decide(c["claimed_ha"], "about", m, MIN_CHANGE_HA).outcome
                    asked[true] += 1
                    right[true] += got == c["verdict"]
                    if got not in (c["verdict"], "cannot_tell"):
                        wrong += 1
                        notes.append(
                            f"- {method}, {rule} dates: {c['id']} says {c['claimed_ha']:,} ha, "
                            f"measured {m.best:,.0f} ({m.low:,.0f} to {m.high:,.0f})"
                        )
            n = len(errors)
            print(
                f"| {method} | {rule} | {median(errors):.1%} | {mean(errors):.1%} "
                f"| {max(errors):.0%} | {sum(e <= 0.25 for e in errors)} of {n} | {inside} of {n} "
                f"| {right[True]} of {asked[True]} | {right[False]} of {asked[False]} | {wrong} |"
            )
    print("\nThresholds from all fires (main, low, high):")
    for method, thresholds in chosen.items():
        print(f"- {method}: " + ", ".join(f"{t / 100:.2f}" for t in thresholds))

    print("\nWrong verdicts:", *notes, sep="\n")


if __name__ == "__main__":
    main()
