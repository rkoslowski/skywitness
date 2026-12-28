"""Build the list of floods for the evals from Copernicus EMS.

Run by hand: uv run python -m evals.floods FOLDER
FOLDER keeps the raw answers. The server allows only a few requests, so this waits between them.
Sizes of test floods are saved for the frozen claims, but never printed.
"""

import argparse
import json
import time
import urllib.error
from datetime import date
from pathlib import Path
from typing import Any

from shapely import from_wkt

from evals.events import DETAIL_URL, LIST_URL, MAX_EXTENT_DEG, WAIT_S, cell, fetch, split

OUTPUT = Path(__file__).parent / "data" / "floods.json"
MIN_FLOODED_HA = 100
MAX_DAYS_TO_MAP = 30
# In a row. The list starts with the newest, and all old activations need an account.
MAX_REFUSED = 3
# The largest extent over the whole flood, as a news report would give it.
# Neither name includes rivers and lakes that are always there.
MAXIMUM = ("Maximum of all extents**", "Maximum flood extent**")
ONE_IMAGE = ("Flooded area", "Flooded area*")

Json = dict[str, Any]


def download(folder: Path) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    listed, url = [], LIST_URL
    while url:
        page = fetch(url)
        listed += page["results"]
        url = page["next"]
    (folder / "list.json").write_text(json.dumps(listed))
    refused = 0
    for item in listed:
        # EMSN codes are risk studies, not events.
        if item["category"]["slug"] != "flood" or not item["code"].startswith("EMSR"):
            continue
        path = folder / f"{item['code']}.json"
        if item["activationTime"] < "2018" or path.exists():
            continue
        try:
            answer = fetch(DETAIL_URL + item["code"])
        except urllib.error.HTTPError as error:
            if error.code != 403:
                raise
            refused += 1
            if refused > MAX_REFUSED:
                return
            answer = {"results": []}  # needs an account, so leave it out
        else:
            refused = 0
        path.write_text(json.dumps(answer))
        time.sleep(WAIT_S)


def flooded(product: Json, names: tuple[str, ...]) -> float | None:
    """Newer maps give the size as `affected`, older ones as `total`."""
    for name in names:
        value = ((product.get("stats") or {}).get(name) or {}).get("None") or {}
        for field in ("affected", "total"):
            if isinstance(size := value.get(field), int | float):
                return float(size)
    return None


def largest_extent(products: list[Json]) -> Json | None:
    """The largest flooded area on finished maps, and the images it was drawn from."""
    images: list[tuple[str, str]] = []
    sizes: list[float] = []
    maxima: list[float] = []
    maps = 0
    for product in products:
        if product["version"]["statusCode"] != "F":
            continue
        one, maximum = flooded(product, ONE_IMAGE), flooded(product, MAXIMUM)
        if one is None and maximum is None:
            continue
        maps += 1
        sizes += [one] if one is not None else []
        maxima += [maximum] if maximum is not None else []
        images += [
            (i["acquisitionTime"], i.get("sensorName") or "unknown")
            for i in product["images"]
            if i.get("acquisitionTime")
        ]
    # With several maps, only the maximum adds up what each of them saw.
    if not images or not (maxima or maps == 1):
        return None
    return {"flooded_ha": max(maxima or sizes), "images": sorted(set(images))}


def read_event(answer: Json) -> Json | None:
    """The mapped area with the largest flood, or None if no map can be used."""
    event = answer["results"][0]
    if len(event["countries"]) != 1:
        return None
    start = event["eventTime"][:10]
    usable = []
    for aoi in event["aois"]:
        found = largest_extent(aoi["products"])
        if not found or found["flooded_ha"] < MIN_FLOODED_HA:
            continue
        west, south, east, north = from_wkt(aoi["extent"]).bounds
        last = found["images"][-1][0][:10]
        days = (date.fromisoformat(last) - date.fromisoformat(start)).days
        if max(east - west, north - south) > MAX_EXTENT_DEG or not 0 <= days <= MAX_DAYS_TO_MAP:
            continue
        usable.append(
            {
                "code": event["code"],
                "place": aoi["name"].strip(),
                "country": event["countries"][0]["name"],
                "start": start,
                "map_day": last,
                "flooded_ha": found["flooded_ha"],
                "images": found["images"],
                "bbox": [round(v, 5) for v in (west, south, east, north)],
                "extent": aoi["extent"],
                "cell": cell((west + east) / 2, (south + north) / 2),
            }
        )
    return max(usable, key=lambda e: e["flooded_ha"]) if usable else None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--offline", action="store_true", help="use only what is in the folder")
    args = parser.parse_args()
    if not args.offline:
        download(args.folder)
    answers = [json.loads(p.read_text()) for p in sorted(args.folder.glob("EMSR*.json"))]
    events = [e for a in answers if a.get("results") and (e := read_event(a))]
    split(events)
    OUTPUT.write_text(json.dumps(events, indent=1, ensure_ascii=False) + "\n")
    for name in ("dev", "test"):
        print(name, sum(e["split"] == name for e in events))


if __name__ == "__main__":
    main()
