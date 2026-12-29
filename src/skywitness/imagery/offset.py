"""Turn stored values into reflectance. For Sentinel-2, see docs/adr/0001."""

import numpy as np

# Rests on pixel tests. The offset and the flag in the item metadata are wrong for
# sentinel-2-l2a, so never read them.
STORED_OFFSET = {"sentinel-2-l2a": 0, "sentinel-2-c1-l2a": 1000}


# USGS gives these for all of Landsat Collection 2, see docs/sources.md.
LANDSAT_SCALE, LANDSAT_OFFSET = 0.0000275, -0.2


def to_reflectance(stored: np.ndarray, collection: str) -> np.ndarray:
    """Share of sunlight reflected, normally 0 to 1. Pixels without data become NaN."""
    values = stored.astype("float32")
    if collection == "landsat-c2-l2":
        return np.where(stored == 0, np.nan, values * LANDSAT_SCALE + LANDSAT_OFFSET)
    return np.where(stored == 0, np.nan, (values - STORED_OFFSET[collection]) / 10_000)
