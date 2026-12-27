"""Score verdicts. Pure functions."""

import random
from collections.abc import Callable, Sequence
from dataclasses import dataclass

VERDICTS = ("supported", "contradicted", "cannot_tell")
# `partly_checked` is an answer, but never the right one for a claim that can be checked as a whole.
# So it counts as a miss, and not as a wrong confident verdict.
CONFIDENT = ("supported", "contradicted")
RESAMPLES = 2000


@dataclass(frozen=True)
class Scored:
    event: str
    want: str
    got: str


def macro_f1(rows: Sequence[Scored]) -> float:
    """Average F1 over the verdicts that occur in the right answers.

    A set without uncheckable claims has no right `cannot_tell`. Such an answer then only counts
    as a miss.
    """
    scores = []
    for verdict in VERDICTS:
        wanted = sum(r.want == verdict for r in rows)
        given = sum(r.got == verdict for r in rows)
        hits = sum(r.want == r.got == verdict for r in rows)
        if wanted:
            scores.append(2 * hits / (wanted + given))
    return sum(scores) / len(scores) if scores else 0.0


def right(rows: Sequence[Scored]) -> float:
    return sum(r.want == r.got for r in rows) / len(rows)


def wrong_confident(rows: Sequence[Scored]) -> float:
    """Share of all claims with a `supported` or `contradicted` that is wrong."""
    return sum(r.got in CONFIDENT and r.got != r.want for r in rows) / len(rows)


def unneeded_cannot_tell(rows: Sequence[Scored]) -> float:
    checkable = [r for r in rows if r.want != "cannot_tell"]
    return sum(r.got == "cannot_tell" for r in checkable) / len(checkable) if checkable else 0.0


METRICS: dict[str, Callable[[Sequence[Scored]], float]] = {
    "macro_f1": macro_f1,
    "right": right,
    "wrong_confident": wrong_confident,
    "unneeded_cannot_tell": unneeded_cannot_tell,
}


def interval(
    rows: Sequence[Scored], metric: Callable[[Sequence[Scored]], float]
) -> tuple[float, float]:
    """95% interval, drawing whole events: claims about one fire are related."""
    by_event: dict[str, list[Scored]] = {}
    for row in rows:
        by_event.setdefault(row.event, []).append(row)
    groups = list(by_event.values())
    rng = random.Random(0)
    values = sorted(
        metric([row for group in rng.choices(groups, k=len(groups)) for row in group])
        for _ in range(RESAMPLES)
    )
    return values[int(0.025 * RESAMPLES)], values[int(0.975 * RESAMPLES) - 1]
