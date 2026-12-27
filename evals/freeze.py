"""Write the test claims once, and store a checksum of every frozen file.

uv run python -m evals.freeze            check the files against their checksums, no network
uv run python -m evals.freeze --write    write them, by hand and only once. About 5 minutes.

Never open the test files, and never print anything from them but their size. They are read once,
for the final result in milestone 5.
"""

import argparse
import hashlib
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from evals.claims import make_claims, make_forest_claims, make_water_claims
from evals.forests import add_loss
from evals.images import DATA
from evals.places import pick
from evals.reservoirs import YEARS, largest_loss, read_month, stable_pair
from evals.uncheckable import path as uncheckable
from skywitness.claims.places import PlaceUnclear, find_places

CLAIMS = DATA / "claims_all_test.json"
PLACES = DATA / "places_all_test.json"
FROZEN = DATA / "frozen_test.json"
FILES = (CLAIMS, PLACES, uncheckable("test"))

Json = dict[str, Any]


def checksums() -> dict[str, str]:
    return {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in FILES}


def changed() -> list[str]:
    """The frozen files that no longer match."""
    now = checksums()
    return [name for name, known in json.loads(FROZEN.read_text()).items() if now[name] != known]


def test_part(file: str) -> list[Json]:
    return [e for e in json.loads((DATA / file).read_text()) if e["split"] == "test"]


def fire_place(fire: Json) -> Json:
    try:
        found = find_places(f"{fire['place']}, {fire['country']}")
    except PlaceUnclear:
        found = []
    chosen = pick(found, fire["bbox"])
    return {"bbox": chosen["bbox"], "kind": "place", "source": chosen["source"] or "user"}


def fires() -> tuple[list[Json], dict[str, Json]]:
    events = test_part("fires.json")
    places = {e["code"]: fire_place(e) for e in events}  # one at a time, for Nominatim
    return [c for e in events for c in make_claims(e)], places


def lakes() -> tuple[list[Json], dict[str, Json]]:
    months = [f"{year}_{month:02}" for year in YEARS for month in range(1, 13)]
    claims, places = [], {}
    with ThreadPoolExecutor(24) as pool:
        for lake in test_part("reservoirs.json"):
            areas = pool.map(lambda m, box=lake["bbox"]: read_month(box, m), months)
            seen = dict(zip(months, areas, strict=True))
            if loss := largest_loss(seen):
                claims += make_water_claims(lake | loss | {"stable": stable_pair(seen)})
                places[lake["name"]] = {"bbox": lake["bbox"], "kind": "reservoir", "source": "map"}
    return claims, places


def forests() -> tuple[list[Json], dict[str, Json]]:
    with ThreadPoolExecutor(8) as pool:
        events = list(pool.map(add_loss, test_part("forests.json")))
    places = {
        e["name"]: {"bbox": e["bbox"], "kind": "place", "source": e["source"]} for e in events
    }
    return [c for e in events for c in make_forest_claims(e)], places


def write() -> None:
    if FROZEN.exists():
        sys.exit("The test set is frozen already. Changing it needs the owner's approval.")
    claims, places = [], {}
    for kind, make in (("wildfire", fires), ("water_loss", lakes), ("forest_loss", forests)):
        made, at = make()
        claims += [claim | {"type": kind} for claim in made]
        places[kind] = {event: at[event] for event in {c["event"]: None for c in made}}
        print(kind, len(made), "claims about", len(places[kind]), "events", flush=True)
    CLAIMS.write_text(json.dumps(claims, indent=1, ensure_ascii=False) + "\n")
    PLACES.write_text(json.dumps(places, indent=1, ensure_ascii=False) + "\n")
    FROZEN.write_text(json.dumps(checksums(), indent=1) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", action="store_true")
    if parser.parse_args().write:
        write()
    if wrong := changed():
        sys.exit(f"Changed since the freeze: {', '.join(wrong)}")
    print("The test set is unchanged.")


if __name__ == "__main__":
    main()
