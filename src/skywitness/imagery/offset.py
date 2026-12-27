"""Turn stored Sentinel-2 values into reflectance. See docs/adr/0001."""

import numpy as np

# Rests on pixel tests. The offset and the flag in the item metadata are wrong for
# sentinel-2-l2a, so never read them.
STORED_OFFSET = {"sentinel-2-l2a": 0, "sentinel-2-c1-l2a": 1000}


def to_reflectance(stored: np.ndarray, collection: str) -> np.ndarray:
    """Share of sunlight reflected, normally 0 to 1. Pixels without data become NaN."""
    values = stored.astype("float32")
    return np.where(stored == 0, np.nan, (values - STORED_OFFSET[collection]) / 10_000)
