"""Save the place that a user would confirm for each development fire.

Run by hand: uv run python -m evals.places
Asks Nominatim once per fire and at most once a second, then writes evals/data/places_dev.json,
so that the evals never call it.
"""

import json
from typing import Any

from evals.areas import DATA, dev_fires
from skywitness.claims.places import Place, PlaceUnclear, find_places

PLACES = DATA / "places_dev.json"
NEAR_DEG = 0.1  # about 10 km: a fire "near" a place does not have to touch it


def is_near(place: Place, fire_bbox: list[float]) -> bool:
    west, south, east, north = place.bbox
    return (
        west < fire_bbox[2] + NEAR_DEG
        and east > fire_bbox[0] - NEAR_DEG
        and south < fire_bbox[3] + NEAR_DEG
        and north > fire_bbox[1] - NEAR_DEG
    )


def pick(places: list[Place], fire_bbox: list[float]) -> dict[str, Any]:
    """The first result near the fire. If there is none, the user would mark it on a map."""
    for position, place in enumerate(places):
        if is_near(place, fire_bbox):
            chosen = "first result" if position == 0 else "other result"
            return {"chosen": chosen, "source": place.source, "bbox": place.bbox}
    west, south, east, north = fire_bbox
    lon, lat = round((west + east) / 2, 4), round((south + north) / 2, 4)
    return {"chosen": "marked by hand", "source": None, "bbox": [lon, lat, lon, lat]}


def main() -> None:
    saved = {}
    for fire in dev_fires():
        try:
            found = find_places(f"{fire['place']}, {fire['country']}")
        except PlaceUnclear:
            found = []
        saved[fire["code"]] = pick(found, fire["bbox"])
        print(fire["code"], fire["place"], "-", saved[fire["code"]]["chosen"])
    lines = ",\n".join(f" {json.dumps(k)}: {json.dumps(v)}" for k, v in saved.items())
    PLACES.write_text(f"{{\n{lines}\n}}\n")


if __name__ == "__main__":
    main()
