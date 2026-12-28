"""Read Sentinel-1 radar passes. Radar sees through cloud and at night.

The images are free on Planetary Computer, but every link needs a token that anyone can ask for.
"""

import json
import urllib.request
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from functools import lru_cache
from time import monotonic

import numpy as np
import odc.stac
import pystac_client
from odc.geo.geobox import GeoBox
from pystac import Item

from skywitness.imagery.search import Bbox, acquired

STAC_URL = "https://planetarycomputer.microsoft.com/api/stac/v1"
TOKEN_URL = "https://planetarycomputer.microsoft.com/api/sas/v1/token/"
COLLECTION = "sentinel-1-rtc"
TOKEN_USED_S = 30 * 60  # it lasts about 45 minutes
_READ_THREADS = 8


@dataclass(frozen=True)
class RadarPass:
    """How strongly the ground sends the radar pulse back, in decibels. NaN where nothing was seen.

    `orbit` says from which side the satellite looked. Only passes of one orbit can be compared.
    """

    time: datetime
    orbit: int
    ids: tuple[str, ...]
    vv_db: np.ndarray


@lru_cache(maxsize=2)
def _token(collection: str, period: int) -> str:
    with urllib.request.urlopen(TOKEN_URL + collection, timeout=30) as response:
        return json.load(response)["token"]


def signed(url: str) -> str:
    return f"{url}?{_token(COLLECTION, int(monotonic() // TOKEN_USED_S))}"


def search_radar(bbox: Bbox, first: date, last: date) -> list[Item]:
    client = pystac_client.Client.open(STAC_URL)
    interval = f"{first}T00:00:00Z/{last}T23:59:59Z"
    return list(client.search(collections=[COLLECTION], bbox=bbox, datetime=interval).items())


def group_radar_passes(items: Iterable[Item]) -> dict[int, list[list[Item]]]:
    """The passes of each orbit, oldest first. One pass is cut into several images."""
    orbits: dict[int, list[list[Item]]] = defaultdict(list)
    for item in sorted(items, key=acquired):
        passes = orbits[item.properties["sat:relative_orbit"]]
        if passes and acquired(item) - acquired(passes[-1][-1]) < timedelta(minutes=10):
            passes[-1].append(item)
        else:
            passes.append([item])
    return dict(orbits)


def read_radar(items: list[Item], grid: GeoBox) -> RadarPass:
    """Averaged from 10 m to the grid, which also smooths the grain that all radar images have."""
    data = odc.stac.load(
        items,
        bands=["vv"],
        geobox=grid,
        groupby="sat:relative_orbit",
        resampling="average",
        patch_url=signed,
        pool=_READ_THREADS,
    )
    if data.sizes["time"] != 1:
        raise ValueError("read_radar needs the items of a single pass")
    power = data["vv"].values[0].astype("float32")
    power[~(power > 0)] = np.nan
    return RadarPass(
        time=acquired(items[0]),
        orbit=items[0].properties["sat:relative_orbit"],
        ids=tuple(item.id for item in items),
        vv_db=10 * np.log10(power),
    )
