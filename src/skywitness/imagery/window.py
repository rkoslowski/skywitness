"""Read one satellite pass for one place onto one grid."""

from dataclasses import dataclass
from typing import Any

import numpy as np
import odc.stac
from odc.geo.geobox import GeoBox
from odc.geo.geom import box
from pystac import Item

from skywitness.imagery.offset import to_reflectance
from skywitness.imagery.planetary import signer
from skywitness.imagery.search import LANDSAT, Bbox

# Scene classification (SCL) classes where the ground is visible: dark ground, plants,
# bare ground, water, unclassified. Dark ground (2) stays in because some charred ground
# is labelled that way. Left out: no data, defective, cloud shadow, cloud, cirrus, snow.
CLEAR_CLASSES = (2, 4, 5, 6, 7)
WATER_CLASS = 6

# Without these, a connection that dies in the middle of a file keeps a check waiting forever. It
# fails after 30 s with less than 1 kB per second, and is then tried again a few times.
GIVE_UP: dict[str, Any] = {
    "GDAL_HTTP_CONNECTTIMEOUT": "20",
    "GDAL_HTTP_LOW_SPEED_TIME": "30",
    "GDAL_HTTP_LOW_SPEED_LIMIT": "1000",
}
# Landsat marks each pixel with bits. Hidden: no data, near a cloud, cirrus, cloud, shadow, snow.
LANDSAT_HIDDEN = 0b111111
LANDSAT_WATER = 1 << 7

# Below this, too little of the place can be seen to judge it. Starting value from SPEC section 5.
MIN_VISIBLE_SHARE = 0.80

_READ_THREADS = 8


@dataclass(frozen=True)
class Window:
    """Reflectance per band, and masks, all on the same grid."""

    bands: dict[str, np.ndarray]
    clear: np.ndarray
    water: np.ndarray

    @property
    def visible_share(self) -> float:
        return float(self.clear.mean())


def make_grid(bbox: Bbox, resolution_m: int = 20) -> GeoBox:
    """A grid in metres, in the map zone of the place."""
    return GeoBox.from_geopolygon(box(*bbox, "EPSG:4326").to_crs("utm"), resolution_m)


def read_window(items: list[Item], bands: tuple[str, ...], grid: GeoBox) -> Window:
    """Read all tiles of one pass. Where tiles overlap, each grid cell gets one value."""
    odc.stac.configure_rio(cloud_defaults=True, aws={"aws_unsigned": True}, **GIVE_UP)
    landsat = items[0].collection_id == LANDSAT
    quality = "qa_pixel" if landsat else "scl"
    data = odc.stac.load(
        items,
        bands=[*bands, quality],
        geobox=grid,
        groupby="solar_day",
        resampling={quality: "nearest", "*": "bilinear"},
        pool=_READ_THREADS,
        patch_url=signer(LANDSAT) if landsat else None,
    )
    if data.sizes["time"] != 1:
        raise ValueError("read_window needs the items of a single pass")
    collection = items[0].collection_id
    if collection is None:
        raise ValueError(f"{items[0].id} has no collection, so its offset rule is unknown")
    marks = data[quality].values[0]
    reflectance = {band: to_reflectance(data[band].values[0], collection) for band in bands}
    has_data = np.all([np.isfinite(values) for values in reflectance.values()], axis=0)
    return Window(
        bands=reflectance,
        clear=((marks & LANDSAT_HIDDEN) == 0 if landsat else np.isin(marks, CLEAR_CLASSES))
        & has_data,
        water=(marks & LANDSAT_WATER) > 0 if landsat else marks == WATER_CLASS,
    )
