"""Pick the satellite pass to use before or after an event."""

from datetime import date, timedelta

from odc.geo.geobox import GeoBox
from pystac import Item

from skywitness.imagery.search import Bbox, group_passes, search_items
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, read_window

SEARCH_DAYS = 30


class NoClearPass(Exception):
    """No pass in the search period shows enough of the place."""

    def __init__(self, first: date, last: date, hidden: bool) -> None:
        self.first, self.last = first, last
        self.hidden = hidden  # there are images, but cloud or gaps hide too much of the place
        super().__init__(
            f"No image between {first} and {last} shows enough of the place."
            if hidden
            else f"No clear enough scene between {first} and {last}."
        )


def nearest_clear_pass(
    collection: str, bbox: Bbox, grid: GeoBox, bands: tuple[str, ...], day: date, step: int
) -> tuple[list[Item], Window]:
    """The closest usable pass on or before `day` (step -1), or on or after it (step 1)."""
    other = day + step * timedelta(days=SEARCH_DAYS)
    first, last = min(day, other), max(day, other)
    passes = group_passes(search_items(collection, bbox, first, last))
    for items in passes[::step]:
        # The cloud layer alone is quick to read and rules out most passes.
        if read_window(items, (), grid).visible_share < MIN_VISIBLE_SHARE:
            continue
        window = read_window(items, bands, grid)
        if window.visible_share >= MIN_VISIBLE_SHARE:
            return items, window
    raise NoClearPass(first, last, hidden=bool(passes))


def closest_clear_pass(
    collection: str, bbox: Bbox, grid: GeoBox, bands: tuple[str, ...], day: date
) -> tuple[list[Item], Window]:
    """For slow changes: the last usable pass up to `day`, or else the first one after it."""
    try:
        return nearest_clear_pass(collection, bbox, grid, bands, day, -1)
    except NoClearPass as before:
        try:
            return nearest_clear_pass(collection, bbox, grid, bands, day, 1)
        except NoClearPass as after:
            hidden = before.hidden or after.hidden
            raise NoClearPass(before.first, after.last, hidden) from None
