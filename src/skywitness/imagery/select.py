"""Pick the satellite pass to use before or after an event."""

from dataclasses import replace
from datetime import date, timedelta

import numpy as np
from odc.geo.geobox import GeoBox
from pystac import Item

from skywitness.imagery.search import Bbox, group_passes, search_items
from skywitness.imagery.window import MIN_VISIBLE_SHARE, Window, read_window

SEARCH_DAYS = 30

# A whole region is put together from several passes. One more is read only if it shows this much
# that was hidden, and no more are read once nearly all is visible.
MIN_NEW_SHARE = 0.02
ENOUGH_SHARE = 0.97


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


def filled(window: Window, other: Window) -> Window:
    """`window`, with its hidden pixels taken from `other`."""
    use = ~window.clear & other.clear
    bands = {name: np.where(use, other.bands[name], old) for name, old in window.bands.items()}
    return replace(
        window,
        bands=bands,
        clear=window.clear | other.clear,
        water=np.where(use, other.water, window.water),
    )


def together(items: list[Item], bands: tuple[str, ...], grid: GeoBox, step: int) -> Window:
    """Several passes as one image. The nearest pass comes first, as in `mosaic`."""
    windows = [read_window(one, bands, grid) for one in group_passes(items)[::step]]
    result = windows[0]
    for window in windows[1:]:
        result = filled(result, window)
    return result


def mosaic(
    collection: str, bbox: Bbox, grid: GeoBox, bands: tuple[str, ...], day: date, step: int
) -> tuple[list[Item], Window]:
    """Like `nearest_clear_pass`, for a region that no single pass shows as a whole."""
    other = day + step * timedelta(days=SEARCH_DAYS)
    first, last = min(day, other), max(day, other)
    passes = group_passes(search_items(collection, bbox, first, last))
    used: list[Item] = []
    result: Window | None = None
    for items in passes[::step]:
        clear = read_window(items, (), grid).clear
        new = clear if result is None else clear & ~result.clear
        if new.mean() < MIN_NEW_SHARE:
            continue
        window = read_window(items, bands, grid)
        result = window if result is None else filled(result, window)
        used += items
        if result.visible_share >= ENOUGH_SHARE:
            break
    if result is None or result.visible_share < MIN_VISIBLE_SHARE:
        raise NoClearPass(first, last, hidden=bool(passes))
    return used, result
