"""Measure burnt area from a before and an after window. Pure functions."""

from dataclasses import dataclass, replace

import numpy as np

from skywitness.imagery.window import Window
from skywitness.measure.patch import (
    REGION_CELL_PX,
    beside,
    in_patches,
    largest_patch,
    patches_area,
)

NIR = "nir08"  # B8A: healthy plants reflect it strongly
SWIR = "swir22"  # B12: charred, dry ground reflects it strongly
BANDS = (NIR, SWIR)

# The plain index, kept to compare with. Only LOW_DNBR was set on development fires, see
# evals/reports/2026-12-27-burnt-area.md.
BURNT_DNBR = 0.27
LOW_DNBR = 0.30  # stricter, so that the low bound has room below the estimate
LOOSE_DNBR = 0.10


@dataclass(frozen=True)
class Method:
    """How much the burn index must fall for the estimate, the low and the high bound."""

    name: str
    burnt: float
    low: float
    high: float
    relative: bool = False


DNBR = Method("dNBR", BURNT_DNBR, LOW_DNBR, LOOSE_DNBR)
# Allows for sparse vegetation. All three values were set on 15 development fires, see
# docs/adr/0012-relative-burn-index.md.
RDNBR = Method("RdNBR", 0.63, 0.81, 0.39, relative=True)
METHOD = RDNBR


@dataclass(frozen=True)
class BurntArea:
    """`area_ha` and `high_ha` assume hidden pixels burnt as often as visible ones.

    `cut_off` means that the fire reaches the edge of the window, so its real area is larger.
    `others_ha` is in other burnt patches: more of the same fire, or other fires.
    """

    area_ha: float
    low_ha: float
    high_ha: float
    visible_share: float
    cut_off: bool = False
    others_ha: float = 0.0
    others_high_ha: float = 0.0


def burn_index(window: Window) -> np.ndarray:
    """NBR: falls when plants burn, because NIR drops and SWIR rises."""
    nir, swir = window.bands[NIR], window.bands[SWIR]
    total = nir + swir
    return np.divide(nir - swir, total, out=np.full_like(total, np.nan), where=total > 0)


def index_fall(before: Window, after: Window, method: Method) -> np.ndarray:
    """How far the index fell, compared with its start if the method is relative."""
    start = burn_index(before)
    fall = start - burn_index(after)
    # The floor keeps bare ground, where the index is near zero, from dividing by zero.
    return fall / np.sqrt(np.maximum(np.abs(start), 0.001)) if method.relative else fall


def measure_burnt_area(
    before: Window,
    after: Window,
    pixel_area_ha: float,
    method: Method = METHOD,
    area: np.ndarray | None = None,
) -> BurntArea:
    """Compare two windows on the same grid, or only `area` of them.

    Water in the before image cannot burn.
    """
    fall = index_fall(before, after, method)
    if area is None:
        area = np.ones(fall.shape, dtype=bool)
    visible = area & before.clear & after.clear & np.isfinite(fall)
    visible_share = float(visible.sum() / area.sum())
    if visible_share == 0:
        raise ValueError("nothing is visible in both images")
    land = visible & ~before.water

    def visible_ha(threshold: float) -> float:
        return float((land & (fall >= threshold)).sum() * pixel_area_ha)

    return BurntArea(
        area_ha=visible_ha(method.burnt) / visible_share,
        low_ha=visible_ha(method.low),
        high_ha=visible_ha(method.high) / visible_share,
        visible_share=visible_share,
    )


def measure_largest_fire(
    before: Window,
    after: Window,
    pixel_area_ha: float,
    method: Method = METHOD,
    part: np.ndarray | None = None,
    fields: np.ndarray | None = None,
) -> tuple[BurntArea, np.ndarray | None]:
    """The largest connected burnt area in a wide window, and where it is.

    The visible share is the lower one of the whole window and the fire, because a cloud over the
    fire matters more than a cloud somewhere else. With `part`, it is the fire that holds these
    pixels, even if another one is larger. Patches that lie mostly on `fields` are no fires. If
    they touch the fire, nobody can tell whether they burned too, so they raise the high bound.
    """
    whole = measure_burnt_area(before, after, pixel_area_ha, method)
    burnt = index_fall(before, after, method) >= method.burnt
    burnt &= before.clear & after.clear & ~before.water
    fires = in_patches(burnt, fields)
    patch = largest_patch(fires, part)
    if patch is None:
        # Scattered pixels are no fire, but they limit how sure we can be of that.
        return BurntArea(0.0, 0.0, whole.area_ha, whole.visible_share), None
    fire = measure_burnt_area(before, after, pixel_area_ha, method, patch)
    inside = burnt & patch
    cut_off = any(side.any() for side in (inside[0], inside[-1], inside[:, 0], inside[:, -1]))
    visible_share = min(fire.visible_share, whole.visible_share)
    others = float((fires & ~patch).sum() * pixel_area_ha) / whole.visible_share

    def beside_ha(kept: np.ndarray) -> float:
        unsure = beside(burnt, kept) & ~fires & ~patch
        return float(unsure.sum() * pixel_area_ha) / whole.visible_share

    own_ha = beside_ha(fires & patch)
    fire = replace(
        fire,
        high_ha=fire.high_ha + own_ha,
        visible_share=visible_share,
        cut_off=cut_off,
        others_ha=others,
        others_high_ha=others + beside_ha(fires) - own_ha,
    )
    return fire, patch


def measure_all_fires(
    before: Window,
    after: Window,
    pixel_area_ha: float,
    fields: np.ndarray,
    inside: np.ndarray,
    method: Method = METHOD,
) -> tuple[BurntArea, np.ndarray]:
    """All burnt patches inside a region, without those on farm fields, and their pixels."""
    fall = index_fall(before, after, method)
    seen = inside & before.clear & after.clear & np.isfinite(fall)
    visible_share = float(seen.sum() / inside.sum())
    if visible_share == 0:
        raise ValueError("nothing is visible in both images")

    changed = seen & ~before.water & (fall >= method.burnt)
    # As for a single fire, only ground in and right around the patches counts for the bounds. Dry
    # meadows and vineyards elsewhere in the region pass the loose threshold too.
    around = patches_area(changed, fields, REGION_CELL_PX, wider=1) & seen & ~before.water
    pixels = changed & patches_area(changed, fields, REGION_CELL_PX)
    low, high = (
        float((around & (fall >= t)).sum() * pixel_area_ha) for t in (method.low, method.high)
    )
    high += float((beside(changed, pixels, REGION_CELL_PX) & ~around).sum() * pixel_area_ha)
    area_ha = float(pixels.sum() * pixel_area_ha)
    return BurntArea(area_ha / visible_share, low, high / visible_share, visible_share), pixels
