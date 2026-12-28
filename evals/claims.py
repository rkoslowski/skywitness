"""Write claims about real fires and reservoirs: a true version and up to three near misses.

Run by hand: uv run python -m evals.claims
Writes evals/data/claims_dev.json and claims_water_dev.json. Test claims are only written when
the test set is frozen.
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


WATER_WORDINGS = (
    "{place} in {country} lost about {size} of its water surface between {when}.",
    "The water surface of {place}, {country}, shrank by about {size} between {when}.",
    "Between {when}, {place} in {country} shrank by roughly {size}.",
)
MOST_PERCENT = 95  # an inflated share must stay below a full loss


def month_end(month: str) -> date:
    first = date.fromisoformat(f"{month}-01")
    return first.replace(day=calendar.monthrange(first.year, first.month)[1])


def make_water_claims(lake: dict[str, Any]) -> list[dict[str, Any]]:
    """In percent if the inflated version is still possible, otherwise in hectares."""
    rng = random.Random(lake["name"])
    inflate, reduce = rng.uniform(*INFLATED), rng.uniform(*REDUCED)
    in_percent = lake["loss_percent"] * inflate <= MOST_PERCENT
    loss = lake["loss_percent"] if in_percent else lake["loss_ha"]
    real = (lake["before"], lake["after"])
    variants = [
        ("true", 1.0, real, "supported"),
        ("inflated", inflate, real, "contradicted"),
        ("reduced", reduce, real, "contradicted"),
    ]
    if lake["stable"]:
        variants.append(("wrong_date", 1.0, tuple(lake["stable"]), "contradicted"))
    claims = []
    for name, factor, (before, after), verdict in variants:
        value = round(loss * factor) if in_percent else round_area(loss * factor)
        first, last = date.fromisoformat(f"{before}-01"), month_end(after)
        text = rng.choice(WATER_WORDINGS).format(
            place=lake["name"],
            country=lake["country"],
            size=f"{value}%" if in_percent else f"{value:,} hectares",
            when=f"{first:%B %Y} and {last:%B %Y}",
        )
        claims.append(
            {
                "id": f"{lake['name'].replace(' ', '-')}-{name}",
                "event": lake["name"],
                "variant": name,
                "text": text,
                "start": first.isoformat(),
                "end": last.isoformat(),
                "claimed": value,
                "unit": "percent" if in_percent else "ha",
                "verdict": verdict,
            }
        )
    return claims


FOREST_WORDINGS = (
    "About {area} hectares of forest were lost around {place}, {country}, {when}.",
    "Around {place} in {country}, roughly {area} hectares of forest were cut down {when}.",
    "{When}, about {area} hectares of forest were cleared around {place}, {country}.",
)
FOREST_YEARS = 4
FOREST_STARTS = (2018, 2019, 2020)
MIN_FOREST_LOSS_HA = 100


def make_forest_claims(place: dict[str, Any]) -> list[dict[str, Any]]:
    """Claims about the forest within 10 km. The map gives only the year of a loss."""
    rng = random.Random(place["name"])
    first = rng.choice(FOREST_STARTS)
    last = first + FOREST_YEARS - 1
    loss = {int(year): ha for year, ha in place["loss_ha"].items()}
    total = sum(loss[year] for year in range(first, last + 1))
    if total < MIN_FOREST_LOSS_HA:
        return []
    variants = [
        ("true", total, first, last, "supported"),
        ("inflated", total * rng.uniform(*INFLATED), first, last, "contradicted"),
        # It may be about one clearing of several, so images cannot settle it. ADR 0015.
        ("reduced", total * rng.uniform(*REDUCED), first, last, "cannot_tell"),
        ("one_year", loss[first + 1], first + 1, first + 1, "supported"),
    ]
    # The images can lie half a year outside the period, so the years next to it count too.
    around = {year: sum(loss[year + n] for n in (-1, 0, 1)) for year in range(2018, 2025)}
    if min(around.values()) <= total / 2:
        year = min(around, key=lambda y: around[y])
        variants.append(("wrong_date", total, year, year, "contradicted"))
    claims = []
    for name, area, start, end, verdict in variants:
        area_ha = round_area(area) if area >= 10 else 0
        if not area_ha:
            continue
        when = f"in {start}" if start == end else f"between {start} and {end}"
        text = rng.choice(FOREST_WORDINGS).format(
            place=place["name"],
            country=place["country"],
            area=f"{area_ha:,}",
            when=when,
            When=when[0].upper() + when[1:],
        )
        claims.append(
            {
                "id": f"{place['name'].replace(' ', '-')}-{name}",
                "event": place["name"],
                "variant": name,
                "text": text,
                "start": f"{start}-01-01",
                "end": f"{end}-12-31",
                "claimed_ha": area_ha,
                "verdict": verdict,
            }
        )
    return claims


def main() -> None:
    sources = (
        ("fires.json", "claims_dev.json", make_claims),
        ("reservoirs.json", "claims_water_dev.json", make_water_claims),
        ("forests.json", "claims_forest_dev.json", make_forest_claims),
    )
    for events_file, claims_file, make in sources:
        events = json.loads((DATA / events_file).read_text())
        claims = [c for e in events if e["split"] == "dev" for c in make(e)]
        text = json.dumps(claims, indent=1, ensure_ascii=False)
        (DATA / claims_file).write_text(text + "\n")
        print(len(claims), "claims in", claims_file)


if __name__ == "__main__":
    main()
