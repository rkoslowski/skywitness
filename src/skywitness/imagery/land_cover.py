"""Read where farm fields are from ESA WorldCover. A harvested field can look like burnt ground."""

import numpy as np
import odc.stac
import pystac_client
from odc.geo.geobox import GeoBox

from skywitness.imagery.planetary import STAC_URL, signer
from skywitness.imagery.search import Bbox

COLLECTION = "esa-worldcover"
YEAR = 2021  # the newest map
CROPLAND = 40


def read_fields(bbox: Bbox, grid: GeoBox) -> np.ndarray:
    """True where most of a pixel is cropland. False where the map has nothing."""
    client = pystac_client.Client.open(STAC_URL)
    period = f"{YEAR}-01-01/{YEAR}-12-31"
    items = list(client.search(collections=[COLLECTION], bbox=bbox, datetime=period).items())
    if not items:
        return np.zeros(grid.shape, dtype=bool)
    data = odc.stac.load(
        items,
        bands=["map"],
        geobox=grid,
        groupby="solar_day",
        resampling="mode",
        patch_url=signer(COLLECTION),
    )
    return (data["map"].values == CROPLAND).any(axis=0)
