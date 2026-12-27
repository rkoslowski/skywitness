"""Write claims about real fires: one true version and three near misses each.

Run by hand: uv run python -m evals.claims
Writes evals/data/claims_dev.json. Test claims are only written when the test set is frozen.
"""

import calendar
import json
import random
from datetime import date
from math import floor, log10
from pathlib import Path
from typing import Any

DATA = Path(__file__).parent / "data"

# Far outside the undecided bands of SPEC section 6, also if a measurement is 15% off.
INFLATED = (2.0, 3.0)
REDUCED = (0.25, 0.40)
EARLIEST_YEAR = 2018  # leaves room for a before image in the archive, which starts in 2017

WORDINGS = (
    "The wildfire near {place}, {country}, burned about {area} hectares {when}.",
    "About {area} hectares burned in a wildfire near {place} in {country} {when}.",
    "{When}, a wildfire destroyed {area} hectares around {place}, {country}.",
    "A fire near {place}, {country}, scorched roughly {area} hectares of land {when}.",
)


def round_area(area_ha: float) -> int:
    """Two leading digits, as in a news report."""
    size = 10 ** (floor(log10(area_ha)) - 1)
    return int(round(area_ha / size) * size)


def period(start: date, end: date) -> tuple[date, date, str]:
    """The claimed period: a month, or the exact days if the fire crossed into the next one."""
    if (start.year, start.month) == (end.year, end.month):
        last = calendar.monthrange(start.year, start.month)[1]
        return start.replace(day=1), start.replace(day=last), f"in {start:%B %Y}"
    return start, end, f"between {start.day} {start:%B} and {end.day} {end:%B %Y}"


def years_earlier(day: date, years: int) -> date:
    return day.replace(
        year=day.year - years, day=28 if (day.month, day.day) == (2, 29) else day.day
    )


def make_claims(event: dict[str, Any]) -> list[dict[str, Any]]:
    # Seeded by event, so adding events never changes existing claims.
    rng = random.Random(event["code"])
    start, end = date.fromisoformat(event["start"]), date.fromisoformat(event["map_day"])
    free = [
        n
        for n in (1, 2, 3)
        if start.year - n >= EARLIEST_YEAR and start.year - n not in event["fire_years"]
    ]
    variants = [
        ("true", 1.0, 0, "supported"),
        ("inflated", rng.uniform(*INFLATED), 0, "contradicted"),
        ("reduced", rng.uniform(*REDUCED), 0, "contradicted"),
    ]
    if free:
        variants.append(("wrong_date", 1.0, free[0], "contradicted"))
    claims = []
    for name, factor, shift, verdict in variants:
        first, last, when = period(years_earlier(start, shift), years_earlier(end, shift))
        area_ha = round_area(event["burnt_ha"] * factor)
        text = rng.choice(WORDINGS).format(
            place=event["place"],
            country=event["country"],
            area=f"{area_ha:,}",
            when=when,
            When=when[0].upper() + when[1:],
        )
        claims.append(
            {
                "id": f"{event['code']}-{name}",
                "event": event["code"],
                "variant": name,
                "text": text,
                "start": first.isoformat(),
                "end": last.isoformat(),
                "claimed_ha": area_ha,
                "verdict": verdict,
            }
        )
    return claims


def main() -> None:
    events = json.loads((DATA / "fires.json").read_text())
    claims = [c for e in events if e["split"] == "dev" for c in make_claims(e)]
    path = DATA / "claims_dev.json"
    path.write_text(json.dumps(claims, indent=1, ensure_ascii=False) + "\n")
    print(len(claims), "claims in", path.name)


if __name__ == "__main__":
    main()
