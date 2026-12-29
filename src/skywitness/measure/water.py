"""Measure how much water surface a lake lost between two windows. Pure functions."""

from dataclasses import dataclass
from datetime import date

import numpy as np

from skywitness.imagery.window import Window
from skywitness.measure.patch import CELL_PX, largest_patch

GREEN = "green"  # B03: water reflects a little of it
NIR = "nir08"  # B8A: water absorbs nearly all of it, mud and plants do not
BANDS = (GREEN, NIR)

# Zero is where green and near-infrared are equal. Compared with other rules in ADR 0027.
WATER_NDWI = 0.0
UNSURE_NDWI = 0.1  # this close to the threshold, a pixel can be shore, mud or plants

# The bounds are at least this share away from the estimate. The shore line alone gave a range that
# held the reference value for only 3 of 11 development reservoirs, because two satellites on two
# days never see quite the same lake. See evals/reports/2026-12-27-water-loss.md.
MIN_MARGIN = 0.20


@dataclass(frozen=True)
class WaterLoss:
    """Losses are never negative. A lake that grew has a loss of zero.

    The areas assume that hidden parts of the lake changed like the visible ones.
    """

    before_ha: float
    after_ha: float
    loss_ha: float
    low_ha: float
    high_ha: float
    loss_percent: float
    low_percent: float
    high_percent: float
    visible_share: float


def comparison_days(start: date, end: date) -> tuple[date, date]:
    """The same day in two years, because lakes rise and fall with the seasons.

    A claim about a single month or summer is compared with one year earlier.
    """
    years = max(1, round((end - start).days / 365.25))
    leap_day = (end.month, end.day) == (2, 29)
    return end.replace(year=end.year - years, day=28 if leap_day else end.day), end


def water_index(window: Window) -> np.ndarray:
    """NDWI: above zero for open water, below zero for land."""
    green, nir = window.bands[GREEN], window.bands[NIR]
    total = green + nir
    return np.divide(green - nir, total, out=np.full_like(total, np.nan), where=total > 0)


def lake_area(before: Window, after: Window, part: np.ndarray | None = None) -> np.ndarray | None:
    """Where the largest lake of the two windows lies, or the one that `part` belongs to."""
    was, now = (w.clear & (water_index(w) > WATER_NDWI) for w in (before, after))
    return largest_patch(was | now, part)


def goes_on_outside(before: Window, after: Window, lake: np.ndarray) -> bool:
    """Water is gone at the edge of the window over 200 m or more, so more is gone behind it.

    A wide river that flows in reaches the edge too, but it stays.
    """
    was, now = (water_index(window) > WATER_NDWI for window in (before, after))
    gone = lake & before.clear & after.clear & was & ~now
    return any(side.sum() >= CELL_PX for side in (gone[0], gone[-1], gone[:, 0], gone[:, -1]))


def measure_water_loss(
    before: Window, after: Window, pixel_area_ha: float, only: np.ndarray | None = None
) -> WaterLoss:
    """Compare two windows on the same grid, using only pixels that are visible in both.

    The visible share is the lower one of the whole window and the lake, because a cloud over the
    lake matters more than a cloud over the hills around it.

    With `only`, the water outside of this area does not count.
    """
    first, last = water_index(before), water_index(after)
    visible = before.clear & after.clear & np.isfinite(first) & np.isfinite(last)
    visible_share = float(visible.mean())
    if visible_share == 0:
        raise ValueError("nothing is visible in both images")
    lake = lake_area(before, after) if only is None else only
    lake_seen = visible_share if lake is None else float(visible[lake].mean())
    if lake_seen == 0:  # clouds cover just the lake, so all we know is that we know nothing
        return WaterLoss(0, 0, 0, 0, 0, 0, 0, 100, 0)
    counted = visible if only is None else visible & only

    def water_ha(index: np.ndarray, threshold: float) -> float:
        return float((counted & (index > threshold)).sum() * pixel_area_ha)

    def loss(first_threshold: float, last_threshold: float) -> tuple[float, float]:
        start = water_ha(first, first_threshold)
        lost = max(0.0, start - water_ha(last, last_threshold))
        return lost, 100 * lost / start if start else 0.0

    best_ha, best_percent = loss(WATER_NDWI, WATER_NDWI)
    # Low: only sure water counts before, and unsure pixels still count as water after.
    low_ha, low_percent = loss(UNSURE_NDWI, -UNSURE_NDWI)
    high_ha, high_percent = loss(-UNSURE_NDWI, UNSURE_NDWI)
    loss_ha = best_ha / lake_seen
    less, more = 1 - MIN_MARGIN, 1 + MIN_MARGIN
    return WaterLoss(
        before_ha=water_ha(first, WATER_NDWI) / lake_seen,
        after_ha=water_ha(last, WATER_NDWI) / lake_seen,
        loss_ha=loss_ha,
        low_ha=min(low_ha, less * loss_ha),
        high_ha=max(high_ha / lake_seen, more * loss_ha),
        loss_percent=best_percent,
        low_percent=min(low_percent, less * best_percent),
        high_percent=min(100.0, max(high_percent, more * best_percent)),
        visible_share=min(visible_share, lake_seen),
    )
