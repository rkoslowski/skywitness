"""Look up a place name with Nominatim, the search service of OpenStreetMap.

Its rules: at most one request a second for the whole application, keep the answers, and say who
is asking. See docs/sources.md. Evals and CI use saved places and never call it.
"""

import fcntl
import hashlib
import json
import math
import os
import re
import time
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from skywitness.imagery.search import Bbox
from skywitness.version import cache_folder

DEFAULT_URL = "https://nominatim.openstreetmap.org/search"
DEFAULT_CLIENT = "satellite-claim-checker/0.1"
WAIT_S = 1.1
MAX_RESULTS = 5
KEEP_EMPTY_S = 24 * 60 * 60  # the map grows, so a place may be found later
KM_PER_DEGREE = 111.32

# Larger than this, the claim names a region and not a place that can be searched for one event.
MAX_PLACE_KM = 80
# Fires can be added up over a whole region, up to this size. ADR 0032.
MAX_REGION_KM = 200

# Leaves out restaurants, bus stops and shops that share their name with a place.
PLACE_CATEGORIES = {"boundary", "landuse", "leisure", "natural", "place", "water", "waterway"}

# Nominatim finds "Zamora, Spain" but not "Zamora province, Spain". With a capital letter, "Region"
# is often a part of the name.
_KIND_OF_REGION = re.compile(
    r"\b(?:[Tt]he )?(?:[Pp]rovince|[Pp]refecture|[Dd]epartment|region)(?: of)?\b"
)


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


def _read_all(answer: list[dict[str, Any]]) -> list[Place]:
    """Best match first, as Nominatim sorted them."""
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
        places.append(place)
    return places


def read_places(answer: list[dict[str, Any]], largest_km: float = MAX_PLACE_KM) -> list[Place]:
    """Leaves out what is too large to search."""
    return [place for place in _read_all(answer) if place.size_km <= largest_km]


def _ask(url: str, fields: dict[str, Any], folder: Path) -> list[dict[str, Any]]:
    """One request. A locked file keeps several processes to one request a second together."""
    client = os.environ.get("SKYWITNESS_CLIENT", DEFAULT_CLIENT)
    fields = fields | {"format": "jsonv2", "accept-language": "en"}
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


def _saved_or_new(key: str, url: str, fields: dict[str, Any]) -> list[dict[str, Any]]:
    folder = cache_folder() / "places"
    folder.mkdir(parents=True, exist_ok=True)
    stored = folder / f"{hashlib.sha256(key.encode()).hexdigest()[:32]}.json"
    try:
        answer = json.loads(stored.read_text())
        if answer or time.time() - stored.stat().st_mtime < KEEP_EMPTY_S:
            return answer
    except (FileNotFoundError, ValueError):  # not asked yet, or stopped while it was saved
        pass
    answer = _ask(url, fields, folder)
    stored.write_text(json.dumps(answer, ensure_ascii=False))
    return answer


def look_up(name: str) -> list[dict[str, Any]]:
    """The saved answer for a name, or a new one."""
    query = " ".join(_KIND_OF_REGION.sub("", name).split()).replace(" ,", ",")
    url = os.environ.get("SKYWITNESS_PLACES_URL", DEFAULT_URL)
    return _saved_or_new(query.lower(), url, {"q": query, "limit": MAX_RESULTS})


def outline(source: str) -> dict[str, Any]:
    """The border of a region as GeoJSON, a little simplified. `source` is as in `Place`."""
    kind, number = source.split("/")
    url = os.environ.get("SKYWITNESS_PLACES_URL", DEFAULT_URL).removesuffix("/search") + "/lookup"
    fields = {"osm_ids": f"{kind[0].upper()}{number}", "polygon_geojson": 1}
    found = _saved_or_new(f"outline {source}", url, fields | {"polygon_threshold": 0.002})
    if not found or found[0]["geojson"]["type"] not in ("Polygon", "MultiPolygon"):
        raise PlaceUnclear(f"The map has no border for {source}.")
    return found[0]["geojson"]


def named_place(name: str) -> Place | None:
    """The best match, also if it is too large to search, such as a state or a long river."""
    places = _read_all(look_up(name))
    return places[0] if places else None


def find_places(name: str, largest_km: float = MAX_PLACE_KM) -> list[Place]:
    """Possible places for a name, best match first. Raises PlaceUnclear if there is none."""
    answer = look_up(name)
    places = read_places(answer, largest_km)
    if places:
        return places
    if _read_all(answer):
        raise PlaceUnclear(f"{name!r} is too large to check as a whole. Search for a place in it.")
    raise PlaceUnclear(f"No usable place was found for {name!r}.")
