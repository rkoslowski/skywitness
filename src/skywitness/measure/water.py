"""Measure how much water surface a lake lost between two windows. Pure functions."""

from dataclasses import dataclass
from datetime import date

import numpy as np

from skywitness.imagery.window import Window

GREEN = "green"  # B03: water reflects a little of it
SWIR = "swir16"  # B11: water absorbs nearly all of it
BANDS = (GREEN, SWIR)

# Starting values from SPEC section 5, checked on development reservoirs.
WATER_MNDWI = 0.0
UNSURE_MNDWI = 0.1  # this close to the threshold, a pixel can be shore, mud or plants

# The bounds are at least this share away from the estimate. The shore line alone gave a range that
# held the reference value for only 3 of 11 development reservoirs, because two satellites on two
# days never see quite the same lake. See evals/reports/2026-12-27-water-loss.md.
MIN_MARGIN = 0.20


@dataclass(frozen=True)
class WaterLoss:
    """Losses are never negative. A lake that grew has a loss of zero."""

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
    """MNDWI: above zero for open water, below zero for land."""
    green, swir = window.bands[GREEN], window.bands[SWIR]
    total = green + swir
    return np.divide(green - swir, total, out=np.full_like(total, np.nan), where=total > 0)


def measure_water_loss(before: Window, after: Window, pixel_area_ha: float) -> WaterLoss:
    """Compare two windows on the same grid, using only pixels that are visible in both."""
    first, last = water_index(before), water_index(after)
    visible = before.clear & after.clear & np.isfinite(first) & np.isfinite(last)
    visible_share = float(visible.mean())
    if visible_share == 0:
        raise ValueError("nothing is visible in both images")

    # The index alone misses open water with sun glint, and the scene classification (SCL) alone
    # misses some shallow water. See evals/reports/2026-12-27-water-loss.md.
    def water_ha(window: Window, index: np.ndarray, threshold: float) -> float:
        return float((visible & ((index > threshold) | window.water)).sum() * pixel_area_ha)

    def loss(first_threshold: float, last_threshold: float) -> tuple[float, float]:
        start = water_ha(before, first, first_threshold)
        lost = max(0.0, start - water_ha(after, last, last_threshold))
        return lost, 100 * lost / start if start else 0.0

    best_ha, best_percent = loss(WATER_MNDWI, WATER_MNDWI)
    # Low: only sure water counts before, and unsure pixels still count as water after.
    low_ha, low_percent = loss(UNSURE_MNDWI, -UNSURE_MNDWI)
    high_ha, high_percent = loss(-UNSURE_MNDWI, UNSURE_MNDWI)
    loss_ha = best_ha / visible_share
    less, more = 1 - MIN_MARGIN, 1 + MIN_MARGIN
    return WaterLoss(
        before_ha=water_ha(before, first, WATER_MNDWI) / visible_share,
        after_ha=water_ha(after, last, WATER_MNDWI) / visible_share,
        loss_ha=loss_ha,
        low_ha=min(low_ha, less * loss_ha),
        high_ha=max(high_ha / visible_share, more * loss_ha),
        loss_percent=best_percent,
        low_percent=min(low_percent, less * best_percent),
        high_percent=min(100.0, max(high_percent, more * best_percent)),
        visible_share=visible_share,
    )
