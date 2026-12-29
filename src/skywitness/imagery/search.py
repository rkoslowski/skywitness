"""Find Sentinel-2 and Landsat scenes and group them into satellite passes."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime

import pystac_client
from pystac import Item
from pystac_client.exceptions import APIError
from pystac_client.stac_api_io import StacApiIO

from skywitness.imagery import planetary

EARTH_SEARCH_URL = "https://earth-search.aws.element84.com/v1"
TIMEOUT_S = 30

SENTINEL_2 = "sentinel-2-l2a"
LANDSAT = "landsat-c2-l2"
# Since this day, every image of Landsat 7 has stripes without data.
LANDSAT_7_BROKEN = date(2003, 5, 31)


def server_url(collection: str) -> str:
    return planetary.STAC_URL if collection == LANDSAT else EARTH_SEARCH_URL


Bbox = tuple[float, float, float, float]  # west, south, east, north in degrees


# How large one pixel is on the ground.
RESOLUTION_M = {SENTINEL_2: 20, LANDSAT: 30}


def middle(bbox: Bbox) -> tuple[float, float]:
    west, south, east, north = bbox
    return (west + east) / 2, (south + north) / 2


def search_items(collection: str, bbox: Bbox, first: date, last: date) -> list[Item]:
    """Raises ConnectionError if the service does not answer."""
    interval = f"{first}T00:00:00Z/{last}T23:59:59Z"
    server = StacApiIO(timeout=TIMEOUT_S, max_retries=2)
    try:
        client = pystac_client.Client.open(server_url(collection), stac_io=server)
        items = client.search(collections=[collection], bbox=bbox, datetime=interval).items()
        return [item for item in items if collection != LANDSAT or usable_landsat(item)]
    except APIError as error:
        raise ConnectionError(f"The image search failed: {error}") from error


def usable_landsat(item: Item) -> bool:
    """Tier 1 lies exactly enough on the map to compare two images."""
    broken = (
        item.properties["platform"] == "landsat-7" and acquired(item).date() >= LANDSAT_7_BROKEN
    )
    return item.properties["landsat:collection_category"] == "T1" and not broken


def pass_id(item: Item) -> str:
    """Satellite, start time and orbit, without the processing version at the end.

    The date alone is not enough: two satellites can image a tile seconds apart.
    """
    if item.collection_id == LANDSAT:
        day, path = acquired(item).date(), item.properties["landsat:wrs_path"]
        return f"{item.properties['platform']} {day} {path}"
    return item.properties["s2:datatake_id"].rsplit("_", 1)[0]


def _tile(item: Item) -> str:
    return item.properties["landsat:wrs_row" if item.collection_id == LANDSAT else "grid:code"]


def acquired(item: Item) -> datetime:
    if item.datetime is None:
        raise ValueError(f"{item.id} has no acquisition time")
    return item.datetime


def _newest_processing(item: Item) -> tuple[tuple[int, ...], str]:
    if item.collection_id == LANDSAT:
        return (), item.properties["created"]
    version = tuple(int(part) for part in item.properties["s2:processing_baseline"].split("."))
    return version, item.properties["s2:generation_time"]


def group_passes(items: Iterable[Item]) -> list[list[Item]]:
    """One list per pass, oldest first, with one item per tile: the newest processing."""
    passes: dict[str, dict[str, Item]] = defaultdict(dict)
    for item in items:
        tiles = passes[pass_id(item)]
        tile = _tile(item)
        if tile not in tiles or _newest_processing(item) > _newest_processing(tiles[tile]):
            tiles[tile] = item
    groups = [sorted(tiles.values(), key=lambda item: item.id) for tiles in passes.values()]
    return sorted(groups, key=lambda group: acquired(group[0]))
