"""How much of a place each satellite pass shows. The website draws it, no verdict uses it."""

from concurrent.futures import ThreadPoolExecutor
from datetime import date
from typing import Any

from odc.geo.geobox import GeoBox
from pystac import Item

from skywitness.imagery.search import Bbox, acquired, group_passes, search_items
from skywitness.imagery.window import make_grid, read_window

COARSE_M = 160  # enough to tell cloud from ground, and quick to read
PASSES_AT_ONCE = 8


def seen(items: list[Item], grid: GeoBox) -> float:
    return read_window(items, (), grid).visible_share


def clear_days(collection: str, bbox: Bbox, first: date, last: date) -> list[dict[str, Any]]:
    """One entry per day, oldest first, with the clearest pass of that day."""
    passes = group_passes(search_items(collection, bbox, first, last))
    grid = make_grid(bbox, COARSE_M)
    with ThreadPoolExecutor(PASSES_AT_ONCE) as pool:
        shares = pool.map(lambda items: seen(items, grid), passes)
        best: dict[str, float] = {}
        for items, share in zip(passes, shares, strict=True):
            day = acquired(items[0]).date().isoformat()
            best[day] = max(best.get(day, 0.0), round(share, 2))
    return [{"day": day, "visible_share": share} for day, share in sorted(best.items())]
