"""Find Sentinel-2 scenes and group them into satellite passes."""

from collections import defaultdict
from collections.abc import Iterable
from datetime import date, datetime

import pystac_client
from pystac import Item
from pystac_client.exceptions import APIError
from pystac_client.stac_api_io import StacApiIO

EARTH_SEARCH_URL = "https://earth-search.aws.element84.com/v1"
TIMEOUT_S = 30

Bbox = tuple[float, float, float, float]  # west, south, east, north in degrees


def middle(bbox: Bbox) -> tuple[float, float]:
    west, south, east, north = bbox
    return (west + east) / 2, (south + north) / 2


def search_items(collection: str, bbox: Bbox, first: date, last: date) -> list[Item]:
    """Raises ConnectionError if the service does not answer."""
    interval = f"{first}T00:00:00Z/{last}T23:59:59Z"
    server = StacApiIO(timeout=TIMEOUT_S, max_retries=2)
    try:
        client = pystac_client.Client.open(EARTH_SEARCH_URL, stac_io=server)
        return list(client.search(collections=[collection], bbox=bbox, datetime=interval).items())
    except APIError as error:
        raise ConnectionError(f"The image search failed: {error}") from error


def pass_id(item: Item) -> str:
    """Satellite, start time and orbit, without the processing version at the end.

    The date alone is not enough: two satellites can image a tile seconds apart.
    """
    return item.properties["s2:datatake_id"].rsplit("_", 1)[0]


def acquired(item: Item) -> datetime:
    if item.datetime is None:
        raise ValueError(f"{item.id} has no acquisition time")
    return item.datetime


def _newest_processing(item: Item) -> tuple[tuple[int, ...], str]:
    version = tuple(int(part) for part in item.properties["s2:processing_baseline"].split("."))
    return version, item.properties["s2:generation_time"]


def group_passes(items: Iterable[Item]) -> list[list[Item]]:
    """One list per pass, oldest first, with one item per tile: the newest processing."""
    passes: dict[str, dict[str, Item]] = defaultdict(dict)
    for item in items:
        tiles = passes[pass_id(item)]
        tile = item.properties["grid:code"]
        if tile not in tiles or _newest_processing(item) > _newest_processing(tiles[tile]):
            tiles[tile] = item
    groups = [sorted(tiles.values(), key=lambda item: item.id) for tiles in passes.values()]
    return sorted(groups, key=lambda group: acquired(group[0]))
