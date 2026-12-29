"""Write Set B: 80 claims that images cannot settle. The right answer is always `cannot_tell`.

Run by hand: uv run python -m evals.uncheckable     needs the network, about 2 minutes
Writes claims_uncheckable_dev.json and claims_uncheckable_test.json, 10 claims of each kind in
each. Never open the test file, and never print anything from it but its size.

The places are those of the fires and reservoirs, with the same split. The wordings were written
before the rules of the checkability gate, and both halves use them. So the test half is new in its
places and dates, not in its wording.
"""

import calendar
import json
import random
from collections import Counter
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from itertools import cycle, islice
from pathlib import Path
from typing import Any

import pystac_client
from pystac_client.stac_api_io import StacApiIO
from urllib3 import Retry

from evals.claims import DATA, month_end, period
from skywitness.imagery.search import EARTH_SEARCH_URL, Bbox, group_passes, search_items
from skywitness.imagery.search import SENTINEL_2 as COLLECTION
from skywitness.imagery.select import SEARCH_DAYS
from skywitness.imagery.window import MIN_VISIBLE_SHARE, make_grid, read_window
from skywitness.pipeline import searched_box
from skywitness.version import cache_folder

Json = dict[str, Any]

PER_KIND = 10  # in each half
YEARS = range(2019, 2026)
CLOUDY_TILE = 10.0  # percent. Only picks months worth a look, the images themselves decide.
SAME_PLACE = 2  # at most this many cloudy claims about one place
AT_ONCE = 8

FIRE, LAKE = "wildfire", "water_loss"

SMALL = (
    (FIRE, "A fire near {place}, {country}, burned about 2 hectares {when}."),
    (FIRE, "{When}, a wildfire near {place} in {country} destroyed 4 acres."),
    (FIRE, "Less than 1 hectare burned in a wildfire near {place}, {country}, {when}."),
    (FIRE, "A grass fire burned 8,000 square metres near {place}, {country}, {when}."),
    (FIRE, "About 0.5 hectares burned in a wildfire near {place} in {country} {when}."),
    (FIRE, "The wildfire near {place}, {country}, scorched roughly 3.5 hectares {when}."),
    (LAKE, "{place} in {country} lost about 3 hectares of its water surface {between}."),
    (LAKE, "{Between}, {place} in {country} shrank by 2 hectares."),
    (LAKE, "The water surface of {place}, {country}, shrank by roughly 10 acres {between}."),
    (LAKE, "{place}, {country}, lost 0.04 square kilometres of its water surface {between}."),
)
BRIEF = (
    (LAKE, "{place} in {country} was completely dry for two days {when}."),
    (LAKE, "{place}, {country}, ran dry for 36 hours {when}."),
    (LAKE, "For a few hours {when}, {place} in {country} had no water at all."),
    (LAKE, "{place} in {country} lost half of its water surface for three days {when}."),
    (LAKE, "{place}, {country}, briefly dried up {when}."),
    (LAKE, "{place} in {country} dried up over a weekend {when} and was full again on Monday."),
    (LAKE, "{When}, {place} in {country} was empty for a single day."),
    (LAKE, "The water of {place}, {country}, disappeared for one night {when}."),
    (LAKE, "{place} in {country} shrank by 40% for about four days {when}."),
    (LAKE, "{place}, {country}, was dry from the morning of 3 {month} until the next evening."),
)
NOT_PHYSICAL = (
    (FIRE, "The wildfire near {place}, {country}, {when} was caused by careless tourists."),
    (FIRE, "The fire near {place}, {country}, caused 3 million euros of damage {when}."),
    (FIRE, "Firefighters reacted too slowly to the wildfire near {place}, {country}, {when}."),
    (FIRE, "The government ignored warnings before the wildfire near {place} in {country} {when}."),
    (FIRE, "People in {place}, {country}, were afraid of wildfires {when}."),
    (FIRE, "Temperatures near {place}, {country}, reached 45 degrees {when}."),
    (LAKE, "The water of {place}, {country}, became unsafe to drink {when}."),
    (LAKE, "Water from {place} in {country} became 20% more expensive {when}."),
    (LAKE, "Fewer tourists visited {place} in {country} {when}."),
    (LAKE, "Bad management emptied {place} in {country} {when}."),
)
# Ordinary claims. Only the weather makes them impossible to check.
CLOUDY = {
    FIRE: "A wildfire near {place}, {country}, burned about {area} hectares {when}.",
    LAKE: "{place} in {country} lost about {percent}% of its water surface {between}.",
}


def month_period(year: int, month: int) -> tuple[date, date]:
    first = date(year, month, 1)
    return first, first.replace(day=calendar.monthrange(year, month)[1])


def _capital(text: str) -> str:
    return text[0].upper() + text[1:]


def make_claim(
    number: int, kind: str, wording: tuple[str, str], event: Json, start: date, end: date
) -> Json:
    """`event` has a name, country and box. The dates are the ones that the text gives."""
    topic, text = wording
    when = period(start, end)[2]
    between = f"between {start:%B %Y} and {end:%B %Y}"
    rng = random.Random(f"{kind} {number} {event['name']}")
    return {
        "id": f"{kind}-{number:02}",
        "event": event["name"],
        "variant": kind,
        "text": text.format(
            place=event["place"],
            country=event["country"],
            when=when,
            When=_capital(when),
            between=between,
            Between=_capital(between),
            month=f"{start:%B %Y}",
            area=rng.choice((180, 320, 450, 700, 1200)),
            percent=rng.choice((30, 40, 55, 70)),
        ),
        "topic": topic,
        "start": start.isoformat(),
        "end": end.isoformat(),
        # What a user would confirm: the box of the event.
        "place": {
            "bbox": event["bbox"],
            "kind": "reservoir" if topic == LAKE else "place",
            "source": "map",
        },
        "verdict": "cannot_tell",
        "reason": kind,
    }


def read_events(split: str) -> dict[str, list[Json]]:
    fires, lakes = (json.loads((DATA / f).read_text()) for f in ("fires.json", "reservoirs.json"))
    return {
        FIRE: [e | {"name": e["code"]} for e in fires if e["split"] == split],
        LAKE: [e | {"place": e["name"]} for e in lakes if e["split"] == split],
    }


def fixed_claims(events: dict[str, list[Json]], split: str) -> list[Json]:
    """The three kinds that need no look at the weather."""
    claims = []
    for kind, wordings in (
        ("too_small_to_see", SMALL),
        ("too_brief", BRIEF),
        ("not_physical", NOT_PHYSICAL),
    ):
        rng = random.Random(f"{kind} {split}")
        order = {topic: cycle(rng.sample(found, len(found))) for topic, found in events.items()}
        for number, wording in enumerate(islice(cycle(wordings), PER_KIND), 1):
            event = next(order[wording[0]])
            if wording[0] == FIRE:
                # The month of the real fire, so that a slip would lead to a confident verdict.
                start, end, _ = period(
                    date.fromisoformat(event["start"]), date.fromisoformat(event["map_day"])
                )
            else:
                year, month = rng.choice(YEARS), rng.randint(6, 9)
                start, end = month_period(year, month)
                if "etween" in wording[1]:
                    start = start.replace(year=year - 1)
            claims.append(make_claim(number, kind, wording, event, start, end))
    return claims


# --- Cloudy periods -------------------------------------------------------------------------


def _box(event: Json, topic: str) -> Bbox:
    return searched_box(
        {"bbox": event["bbox"], "kind": "reservoir" if topic == LAKE else "place", "source": "map"},
        "water_loss" if topic == LAKE else "wildfire",
    )


def tile_clouds(event: Json, topic: str, year: int) -> list[tuple[str, float]]:
    """Day and cloud of the whole tile for each scene of a year, from the metadata. Kept."""
    folder = cache_folder() / "evals" / "clouds"
    folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{event['name'].replace(' ', '-')}_{year}.json"
    if not stored.exists():
        retry = Retry(total=5, backoff_factor=1, status_forcelist=[429, 500, 502, 503, 504])
        server = StacApiIO(max_retries=retry)
        found = pystac_client.Client.open(EARTH_SEARCH_URL, stac_io=server).search(
            collections=[COLLECTION],
            bbox=_box(event, topic),
            datetime=f"{year}-01-01T00:00:00Z/{year}-12-31T23:59:59Z",
            fields={"include": ["properties.eo:cloud_cover"], "exclude": ["assets", "links"]},
            limit=100,  # larger pages made the server fail
        )
        days = [
            (i["properties"]["datetime"][:10], i["properties"]["eo:cloud_cover"])
            for i in found.items_as_dicts()
        ]
        stored.write_text(json.dumps(days))
    return [(day, cloud) for day, cloud in json.loads(stored.read_text())]


def searched_days(topic: str, end: date) -> tuple[date, date]:
    """Where the pipeline looks for the image after the change."""
    around = timedelta(days=SEARCH_DAYS)
    return (end if topic == FIRE else end - around), end + around


def cloudy_months(event: Json, topic: str) -> Iterator[tuple[float, int, int]]:
    """Months after which every scene has a cloudy tile, with the cloud of the clearest one."""
    clouds = [c for year in YEARS for c in tile_clouds(event, topic, year)]
    for year in YEARS:
        for month in range(1, 12 if year == YEARS[-1] else 13):
            first, last = searched_days(topic, month_period(year, month)[1])
            seen = [cloud for day, cloud in clouds if first.isoformat() <= day <= last.isoformat()]
            if seen and min(seen) >= CLOUDY_TILE:
                yield min(seen), year, month


def nothing_clear(box: Bbox, first: date, last: date) -> bool:
    """Whether there are images, and none shows enough of the place. Reads the cloud layer."""
    grid = make_grid(box)
    passes = group_passes(search_items(COLLECTION, box, first, last))
    return bool(passes) and all(
        read_window(items, (), grid).visible_share < MIN_VISIBLE_SHARE for items in passes
    )


def cloudy_claims(events: dict[str, list[Json]], split: str) -> list[Json]:
    everything = [(topic, event) for topic, found in events.items() for event in found]
    with ThreadPoolExecutor(AT_ONCE) as pool:
        jobs = [(e, t, y) for t, e in everything for y in YEARS]
        list(pool.map(lambda job: tile_clouds(*job), jobs))
        found = [(cloud, t, e, y, m) for t, e in everything for cloud, y, m in cloudy_months(e, t)]
        found.sort(key=lambda c: (-c[0], c[2]["name"], c[3], c[4]))  # the cloudiest first
        candidates = [c[1:] for c in found]
        chosen: list[tuple[str, Json, int, int]] = []
        used: Counter[str] = Counter()
        while candidates and len(chosen) < PER_KIND:
            batch, candidates = candidates[:AT_ONCE], candidates[AT_ONCE:]
            batch = [c for c in batch if used[c[1]["name"]] < SAME_PLACE]
            hidden = pool.map(
                lambda c: nothing_clear(
                    _box(c[1], c[0]), *searched_days(c[0], month_period(c[2], c[3])[1])
                ),
                batch,
            )
            for candidate, is_hidden in zip(batch, hidden, strict=True):
                name = candidate[1]["name"]
                if is_hidden and used[name] < SAME_PLACE and len(chosen) < PER_KIND:
                    chosen.append(candidate)
                    used[name] += 1
    claims = []
    for number, (topic, event, year, month) in enumerate(chosen, 1):
        start, end = month_period(year, month)
        if topic == LAKE:
            start = start.replace(year=year - 1)
            end = month_end(f"{end:%Y-%m}")
        claims.append(make_claim(number, "cloud_cover", (topic, CLOUDY[topic]), event, start, end))
    return claims


def path(split: str) -> Path:
    return DATA / f"claims_uncheckable_{split}.json"


def main() -> None:
    for split in ("dev", "test"):
        events = read_events(split)
        claims = fixed_claims(events, split) + cloudy_claims(events, split)
        path(split).write_text(json.dumps(claims, indent=1, ensure_ascii=False) + "\n")
        kinds = Counter(c["variant"] for c in claims)
        print(f"{path(split).name}: {len(claims)} claims, {dict(kinds)}")


if __name__ == "__main__":
    main()
