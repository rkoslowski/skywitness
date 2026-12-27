"""Tests on stored windows of real scenes over the edge of the Paüls scar."""

import numpy as np
import pytest
from conftest import LoadPass
from make_windows import BBOX

from skywitness.imagery.offset import to_reflectance
from skywitness.imagery.window import make_grid, read_window
from skywitness.measure.wildfire import BANDS, DNBR, BurntArea, measure_burnt_area

BEFORE, AFTER = "2025-06-28", "2025-07-15"


def test_missing_pixels_become_nan() -> None:
    stored = np.array([0, 1000, 3000], dtype="uint16")
    np.testing.assert_allclose(to_reflectance(stored, "sentinel-2-l2a"), [np.nan, 0.1, 0.3])
    np.testing.assert_allclose(to_reflectance(stored, "sentinel-2-c1-l2a"), [np.nan, 0.0, 0.2])


@pytest.mark.parametrize("day", [BEFORE, AFTER])
def test_both_collections_give_matching_reflectance(stored_pass: LoadPass, day: str) -> None:
    grid = make_grid(BBOX)
    main = read_window(stored_pass("sentinel-2-l2a", day), BANDS, grid)
    check = read_window(stored_pass("sentinel-2-c1-l2a", day), BANDS, grid)
    for band in BANDS:
        gap = np.abs(main.bands[band] - check.bands[band])
        assert np.nanpercentile(gap, 99) < 0.001  # following the listed offset gives 0.1
        assert np.isfinite(gap).all()


def test_overlapping_tiles_are_not_counted_twice(stored_pass: LoadPass) -> None:
    # The plain index, because this is about the tiles and not about where a burn begins.
    grid = make_grid(BBOX)
    before, after = (stored_pass("sentinel-2-l2a", day) for day in (BEFORE, AFTER))

    def burnt(tiles: slice) -> BurntArea:
        windows = [read_window(items[tiles], BANDS, grid) for items in (before, after)]
        return measure_burnt_area(windows[0], windows[1], 0.04, DNBR)

    both, first, second = burnt(slice(None)), burnt(slice(0, 1)), burnt(slice(1, 2))
    # Each tile alone covers the whole place, so adding them would double the area.
    assert first.visible_share > 0.99 and second.visible_share > 0.99
    assert first.area_ha > 10  # the window does contain part of the scar
    assert both.area_ha == pytest.approx(first.area_ha, rel=0.03)
    assert both.area_ha == pytest.approx(second.area_ha, rel=0.03)


def test_two_passes_are_refused(stored_pass: LoadPass) -> None:
    items = stored_pass("sentinel-2-l2a", BEFORE) + stored_pass("sentinel-2-l2a", AFTER)
    with pytest.raises(ValueError, match="single pass"):
        read_window(items, BANDS, make_grid(BBOX))
