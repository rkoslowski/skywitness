"""Measure lost forest from one image per year. Pure functions."""

from dataclasses import dataclass
from datetime import date
from itertools import pairwise

import numpy as np

from skywitness.imagery.forest_map import FOREST_COVER
from skywitness.imagery.window import Window

NIR = "nir08"  # B8A: healthy leaves reflect it strongly
SWIR = "swir16"  # B11: water in the leaves absorbs it
BANDS = (NIR, SWIR)

# An image may lie this far inside the period, so that it need not be nearly a year outside of it.
# Only for long periods. In a short one, the change could be over before the first image.
EDGE_DAYS = 45
LONG_PERIOD_DAYS = 180

# A pixel counts only if it and at least this many of the 9 pixels around it changed.
MIN_CHANGED_OF_9 = 5


# The spread of the falls is never taken as smaller than this, or as a sign of loss below MIN_FALL.
MIN_SPREAD = 0.01
MIN_FALL = 0.08


@dataclass(frozen=True)
class Method:
    """How far the moisture index must fall for the estimate, the low and the high bound.

    In spreads: how much the forest at this place usually varies from one image to the next.
    """

    name: str
    lost: float
    low: float
    high: float


# Set on 42 development places, see docs/adr/0015-forest-claims.md.
METHOD = Method("NDMI, yearly", 5.0, 6.0, 2.5)


@dataclass(frozen=True)
class LostForest:
    """`area_ha` and `high_ha` assume that hidden forest was lost as often as visible forest."""

    area_ha: float
    low_ha: float
    high_ha: float
    forest_ha: float
    visible_share: float


def season_day(year: int, lon: float, lat: float) -> date:
    """When the trees are in full leaf, or when a wet region has its dry and clearest weather."""
    if abs(lat) > 23.5:
        return date(year, 7, 15) if lat > 0 else date(year, 1, 15)
    borneo_and_sumatra = lon > 95 and lat < 8  # wet in February, also north of the equator
    return date(year, 2, 1) if lat > 0 and not borneo_and_sumatra else date(year, 8, 1)


def comparison_days(start: date, end: date, where: tuple[float, float], today: date) -> list[date]:
    """The same day in every year, from before the period until after it. `where` is lon and lat.

    Trees without leaves or in the dry season look like lost forest, so the season must match. And
    cleared land can be green again after two years, so the first and the last day are not enough.
    """
    edge = EDGE_DAYS if (end - start).days >= LONG_PERIOD_DAYS else 0
    last = next(
        day
        for year in range(end.year, end.year + 3)
        if (day := season_day(year, *where)) and (end - day).days <= edge
    )
    if last > today:
        last = today if (today.month, today.day) != (2, 29) else today.replace(day=28)
    first = next(
        year
        for year in range(last.year - 1, start.year - 3, -1)
        if (last.replace(year=year) - start).days <= edge
    )
    return [last.replace(year=year) for year in range(first, last.year + 1)]


def period_share(start: date, end: date, before: date, after: date) -> float:
    """How much of the time between the two images lies in the claimed period."""
    inside = (min(end, after) - max(start, before)).days
    return max(0.0, min(1.0, inside / max(1, (after - before).days)))


def moisture_index(window: Window) -> np.ndarray:
    """NDMI: falls when trees go, because dry leaves and bare ground reflect more SWIR."""
    nir, swir = window.bands[NIR], window.bands[SWIR]
    total = nir + swir
    return np.divide(nir - swir, total, out=np.full_like(total, np.nan), where=total > 0)


def without_specks(changed: np.ndarray) -> np.ndarray:
    """Leaves out single pixels, which are mostly haze or a small shift between the images."""
    height, width = changed.shape
    padded = np.pad(changed.astype(np.int8), 1)
    around = sum(padded[y : y + height, x : x + width] for y in range(3) for x in range(3))
    return changed & (around >= MIN_CHANGED_OF_9)


def fall_in_spreads(
    before: np.ndarray, after: np.ndarray, forest: np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """How far the index fell, beyond what the whole forest did, and the same in usual spreads.

    Most of a forest stays, so its median change is the weather and its spread is the noise.
    """
    fall = before - after
    fall = fall - np.median(fall[forest])
    # 1.4826 turns the median distance into a standard deviation, without being moved by clearings.
    spread = 1.4826 * float(np.median(np.abs(fall[forest])))
    return fall, fall / max(spread, MIN_SPREAD)


def lost_pixels(windows: list[Window], tree_cover: np.ndarray, spreads: float) -> np.ndarray:
    """Where forest was lost from one window to the next, if the fall was at least this large."""
    forest = (tree_cover >= FOREST_COVER) & ~windows[0].water
    lost = np.zeros(forest.shape, dtype=bool)
    for before, after in pairwise(windows):
        start, end = moisture_index(before), moisture_index(after)
        seen = forest & before.clear & after.clear & np.isfinite(start) & np.isfinite(end)
        if seen.any():
            fall, in_spreads = fall_in_spreads(start, end, seen)
            lost |= without_specks(seen & (fall >= MIN_FALL) & (in_spreads >= spreads))
    return lost


def measure_lost_forest(
    windows: list[Window],
    tree_cover: np.ndarray,
    pixel_area_ha: float,
    method: Method = METHOD,
) -> LostForest:
    """All forest lost from the first to the last window, in one piece or many, each place once.

    `windows` are in the order of time. `tree_cover` is in percent.
    """
    first, last = windows[0], windows[-1]
    visible = first.clear & last.clear
    visible_share = float(visible.mean())
    if visible_share == 0:
        raise ValueError("nothing is visible in both images")
    forest = (tree_cover >= FOREST_COVER) & ~first.water

    def visible_ha(area: np.ndarray) -> float:
        return float((area & visible).sum() * pixel_area_ha)

    return LostForest(
        area_ha=visible_ha(lost_pixels(windows, tree_cover, method.lost)) / visible_share,
        low_ha=visible_ha(lost_pixels(windows, tree_cover, method.low)),
        high_ha=visible_ha(lost_pixels(windows, tree_cover, method.high)) / visible_share,
        forest_ha=visible_ha(forest) / visible_share,
        visible_share=visible_share,
    )
