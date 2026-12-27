"""Measure burnt area from a before and an after window. Pure functions."""

from dataclasses import dataclass

import numpy as np

from skywitness.imagery.window import Window

NIR = "nir08"  # B8A: healthy plants reflect it strongly
SWIR = "swir22"  # B12: charred, dry ground reflects it strongly
BANDS = (NIR, SWIR)

# Starting values from SPEC section 5. Only LOW_DNBR was set on development fires, see
# evals/reports/2026-12-27-burnt-area.md.
BURNT_DNBR = 0.27
LOW_DNBR = 0.30  # stricter, so that the low bound has room below the estimate
LOOSE_DNBR = 0.10


@dataclass(frozen=True)
class BurntArea:
    """`area_ha` and `high_ha` assume hidden pixels burnt as often as visible ones."""

    area_ha: float
    low_ha: float
    high_ha: float
    visible_share: float


def burn_index(window: Window) -> np.ndarray:
    """NBR: falls when plants burn, because NIR drops and SWIR rises."""
    nir, swir = window.bands[NIR], window.bands[SWIR]
    total = nir + swir
    return np.divide(nir - swir, total, out=np.full_like(total, np.nan), where=total > 0)


def measure_burnt_area(before: Window, after: Window, pixel_area_ha: float) -> BurntArea:
    """Compare two windows on the same grid. Water in the before image cannot burn."""
    change = burn_index(before) - burn_index(after)
    visible = before.clear & after.clear & np.isfinite(change)
    visible_share = float(visible.mean())
    if visible_share == 0:
        raise ValueError("nothing is visible in both images")
    land = visible & ~before.water

    def visible_ha(threshold: float) -> float:
        return float((land & (change >= threshold)).sum() * pixel_area_ha)

    return BurntArea(
        area_ha=visible_ha(BURNT_DNBR) / visible_share,
        low_ha=visible_ha(LOW_DNBR),
        high_ha=visible_ha(LOOSE_DNBR) / visible_share,
        visible_share=visible_share,
    )
