"""Pick the satellite pass to use before or after an event."""

from datetime import date, timedelta

from odc.geo.geobox import GeoBox
from pystac import Item

from skywitness.imagery.search import Bbox, group_passes, search_items
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, read_window

SEARCH_DAYS = 30


class NoClearPass(Exception):
    """No pass in the search period shows enough of the place."""


def nearest_clear_pass(
    collection: str, bbox: Bbox, grid: GeoBox, bands: tuple[str, ...], day: date, step: int
) -> tuple[list[Item], Window]:
    """The closest usable pass on or before `day` (step -1), or on or after it (step 1)."""
    other = day + step * timedelta(days=SEARCH_DAYS)
    first, last = min(day, other), max(day, other)
    for items in group_passes(search_items(collection, bbox, first, last))[::step]:
        # The cloud layer alone is quick to read and rules out most passes.
        if read_window(items, (), grid).visible_share < MIN_VISIBLE_SHARE:
            continue
        window = read_window(items, bands, grid)
        if window.visible_share >= MIN_VISIBLE_SHARE:
            return items, window
    raise NoClearPass(f"No clear enough scene between {first} and {last}.")


def closest_clear_pass(
    collection: str, bbox: Bbox, grid: GeoBox, bands: tuple[str, ...], day: date
) -> tuple[list[Item], Window]:
    """For slow changes: the last usable pass up to `day`, or else the first one after it."""
    try:
        return nearest_clear_pass(collection, bbox, grid, bands, day, -1)
    except NoClearPass:
        return nearest_clear_pass(collection, bbox, grid, bands, day, 1)
