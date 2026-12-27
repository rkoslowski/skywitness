"""Build the list of wildfires for the evals from Copernicus EMS.

Run by hand: uv run python -m evals.events FOLDER
FOLDER keeps the raw answers, so that a second run asks the server for little. The server
allows only a few requests, so this waits between them.
"""

import argparse
import hashlib
import json
import time
import urllib.error
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

from shapely import box, from_wkt

LIST_URL = "https://mapping.emergency.copernicus.eu/activations/api/activations/?limit=500"
DETAIL_URL = (
    "https://rapidmapping.emergency.copernicus.eu/backend/dashboard-api/public-activations/?code="
)
OUTPUT = Path(__file__).parent / "data" / "fires.json"
WAIT_S = 2

MIN_BURNT_HA = 100  # well above the smallest measurable change
MAX_DAYS_TO_MAP = 30
MAX_EXTENT_DEG = 0.6  # leaves out maps of a whole region

# Neighbouring fires share a cell, so they always land on the same side of the split.
CELL_DEG = 2
# Used while building the measurement, so it may never be in the test set.
DEVELOPED_ON = "EMSR812"


def fetch(url: str) -> Any:
    for _ in range(5):
        try:
            with urllib.request.urlopen(url, timeout=30) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            if error.code != 429:
                raise
            time.sleep(int(error.headers.get("Retry-After") or 30))
    raise RuntimeError(f"still too many requests: {url}")


def download(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    listed, url = [], LIST_URL
    while url:
        page = fetch(url)
        listed += page["results"]
        url = page["next"]
    (folder / "list.json").write_text(json.dumps(listed))
    for item in listed:
        # EMSN codes are risk studies, not events.
        if item["category"]["slug"] != "fire" or not item["code"].startswith("EMSR"):
            continue
        path = folder / f"{item['code']}.json"
        if item["activationTime"] >= "2018" and not path.exists():
            path.write_text(json.dumps(fetch(DETAIL_URL + item["code"])))
            time.sleep(WAIT_S)


def final_map(products: list[dict[str, Any]]) -> tuple[float, str] | None:
    """Burnt hectares and image date of the last finished map. Earlier maps are partial."""
    maps = []
    for product in products:
        burnt = ((product.get("stats") or {}).get("Burnt area") or {}).get("None") or {}
        days = [i["acquisitionTime"][:10] for i in product["images"] if i.get("acquisitionTime")]
        if product["version"]["statusCode"] == "F" and days:
            maps.append((max(days), product["type"] == "GRA", burnt.get("total")))
    if not maps:
        return None
    day, _, burnt_ha = max(maps, key=lambda m: m[:2])
    return (float(burnt_ha), day) if isinstance(burnt_ha, int | float) else None


def cell(lon: float, lat: float) -> str:
    return f"{int(lon // CELL_DEG)}_{int(lat // CELL_DEG)}"


def read_event(answer: dict[str, Any]) -> dict[str, Any] | None:
    """One usable fire, or None. Only maps of a single place, so that the name is clear."""
    event = answer["results"][0]
    if len(event["aois"]) != 1 or len(event["countries"]) != 1:
        return None
    aoi = event["aois"][0]
    found = final_map(aoi["products"])
    if not found:
        return None
    burnt_ha, map_day = found
    start = event["eventTime"][:10]
    west, south, east, north = from_wkt(aoi["extent"]).bounds
    days = (date.fromisoformat(map_day) - date.fromisoformat(start)).days
    if (
        burnt_ha < MIN_BURNT_HA
        or not 0 <= days <= MAX_DAYS_TO_MAP
        or max(east - west, north - south) > MAX_EXTENT_DEG
    ):
        return None
    return {
        "code": event["code"],
        "place": aoi["name"].strip(),
        "country": event["countries"][0]["name"],
        "start": start,
        "map_day": map_day,
        "burnt_ha": burnt_ha,
        "bbox": [round(v, 5) for v in (west, south, east, north)],
        "cell": cell((west + east) / 2, (south + north) / 2),
    }


def add_fire_years(events: list[dict[str, Any]], listed: list[dict[str, Any]]) -> None:
    """Years with any mapped fire within about 50 km, so that a shifted date is really wrong."""
    fires = [
        (from_wkt(item["centroid"]), int(item["activationTime"][:4]))
        for item in listed
        if item["category"]["slug"] == "fire" and item["centroid"]
    ]
    for event in events:
        place = box(*event["bbox"])
        event["fire_years"] = sorted({y for point, y in fires if place.distance(point) < 0.5})


def in_dev(cell_name: str) -> bool:
    return hashlib.sha256(cell_name.encode()).digest()[0] % 2 == 0


def split(events: list[dict[str, Any]]) -> None:
    """Assign whole cells to development or test. Adding events later never moves one."""
    developed = {e["cell"] for e in events if e["code"] == DEVELOPED_ON}
    for event in events:
        event["split"] = "dev" if in_dev(event["cell"]) or event["cell"] in developed else "test"


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--offline", action="store_true", help="use only what is in the folder")
    args = parser.parse_args()
    if not args.offline:
        download(args.folder)
    answers = [json.loads(p.read_text()) for p in sorted(args.folder.glob("EMSR*.json"))]
    events = [e for a in answers if a.get("results") and (e := read_event(a))]
    add_fire_years(events, json.loads((args.folder / "list.json").read_text()))
    split(events)
    OUTPUT.write_text(json.dumps(events, indent=1, ensure_ascii=False) + "\n")
    for name in ("dev", "test"):
        print(name, sum(e["split"] == name for e in events))


if __name__ == "__main__":
    main()
