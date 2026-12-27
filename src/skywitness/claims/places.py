"""Look up a place name with Nominatim, the search service of OpenStreetMap.

Its rules: at most one request a second for the whole application, keep the answers, and say who
is asking. See docs/sources.md. Evals and CI use saved places and never call it.
"""

import fcntl
import hashlib
import json
import math
import os
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skywitness.imagery.search import Bbox

DEFAULT_URL = "https://nominatim.openstreetmap.org/search"
DEFAULT_CLIENT = "satellite-claim-checker/0.1"
WAIT_S = 1.1
MAX_RESULTS = 5
KM_PER_DEGREE = 111.32

# Larger than this, the claim names a region and not a place that can be searched for one event.
MAX_PLACE_KM = 80

# Leaves out restaurants, bus stops and shops that share their name with a place.
PLACE_CATEGORIES = {"boundary", "landuse", "leisure", "natural", "place", "water", "waterway"}


class PlaceUnclear(Exception):
    """The name leads to no usable place."""


@dataclass(frozen=True)
class Place:
    name: str
    bbox: Bbox
    kind: str  # for example village, water or island
    source: str  # OpenStreetMap object, for example relation/341712

    @property
    def size_km(self) -> float:
        west, south, east, north = self.bbox
        width = (east - west) * KM_PER_DEGREE * math.cos(math.radians((south + north) / 2))
        return max(width, (north - south) * KM_PER_DEGREE)


def cache_folder() -> Path:
    return Path(os.environ.get("SKYWITNESS_CACHE", "~/.cache/skywitness")).expanduser()


def widen(bbox: Bbox, margin_km: float) -> Bbox:
    west, south, east, north = bbox
    up = margin_km / KM_PER_DEGREE
    side = up / math.cos(math.radians((south + north) / 2))
    return (
        round(west - side, 5),
        round(south - up, 5),
        round(east + side, 5),
        round(north + up, 5),
    )


def read_places(answer: list[dict[str, Any]]) -> list[Place]:
    """Best match first, as Nominatim sorted them. Leaves out what is too large to search."""
    places = []
    for found in answer:
        if found["category"] not in PLACE_CATEGORIES:
            continue
        south, north, west, east = (float(v) for v in found["boundingbox"])
        place = Place(
            name=found["display_name"],
            bbox=(west, south, east, north),
            kind=found.get("addresstype") or found.get("type") or "",
            source=f"{found['osm_type']}/{found['osm_id']}",
        )
        if place.size_km <= MAX_PLACE_KM:
            places.append(place)
    return places


def _ask(query: str, folder: Path) -> list[dict[str, Any]]:
    """One request. A locked file keeps several processes to one request a second together."""
    url = os.environ.get("SKYWITNESS_PLACES_URL", DEFAULT_URL)
    client = os.environ.get("SKYWITNESS_CLIENT", DEFAULT_CLIENT)
    fields = {"q": query, "format": "jsonv2", "limit": MAX_RESULTS, "accept-language": "en"}
    request = urllib.request.Request(
        f"{url}?{urllib.parse.urlencode(fields)}", headers={"User-Agent": client}
    )
    with (folder / "last_request").open("a+") as last:
        fcntl.flock(last, fcntl.LOCK_EX)
        wait = os.fstat(last.fileno()).st_mtime + WAIT_S - time.time()
        if last.tell() and wait > 0:
            time.sleep(min(wait, WAIT_S))
        try:
            with urllib.request.urlopen(request, timeout=30) as response:
                return json.load(response)
        finally:
            last.write(".")


def find_places(name: str) -> list[Place]:
    """Possible places for a name, best match first. Raises PlaceUnclear if there is none."""
    query = " ".join(name.split())
    folder = cache_folder() / "places"
    folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{hashlib.sha256(query.lower().encode()).hexdigest()[:32]}.json"
    if stored.exists():
        answer = json.loads(stored.read_text())
    else:
        answer = _ask(query, folder)
        stored.write_text(json.dumps(answer, ensure_ascii=False))
    places = read_places(answer)
    if not places:
        raise PlaceUnclear(f"No usable place was found for {query!r}.")
    return places
