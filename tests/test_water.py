from datetime import date

import numpy as np
import pytest

from skywitness.imagery.window import Window
from skywitness.measure.water import (
    GREEN,
    SWIR,
    comparison_days,
    measure_water_loss,
    water_index,
)


def window(
    mndwi: list[float], clear: list[bool] | None = None, water: list[bool] | None = None
) -> Window:
    """A one-row window with the wanted water index: green + SWIR is always 0.2."""
    index = np.array([mndwi])
    return Window(
        bands={GREEN: 0.1 * (1 + index), SWIR: 0.1 * (1 - index)},
        clear=np.array([clear or [True] * len(mndwi)]),
        water=np.array([water or [False] * len(mndwi)]),
    )


def test_water_index() -> None:
    np.testing.assert_allclose(water_index(window([0.8, -0.3])), [[0.8, -0.3]])


def test_loss_in_hectares_and_percent() -> None:
    result = measure_water_loss(
        window([0.8] * 4 + [-0.5]), window([0.8, -0.5, -0.5, -0.5, -0.5]), 2
    )
    assert (result.before_ha, result.after_ha, result.loss_ha) == (8, 2, 6)
    assert result.loss_percent == 75


def test_the_range_is_at_least_a_fifth_either_way() -> None:
    before, after = window([0.8] * 4 + [-0.5]), window([0.8, 0.8, -0.5, -0.5, -0.5])
    result = measure_water_loss(before, after, 5)
    assert (result.low_ha, result.loss_ha, result.high_ha) == pytest.approx((8, 10, 12))
    assert (result.low_percent, result.high_percent) == pytest.approx((40, 60))


def test_no_lake_can_lose_more_than_all_its_water() -> None:
    result = measure_water_loss(window([0.8, 0.8]), window([-0.5, -0.5]), 1)
    assert (result.low_percent, result.loss_percent, result.high_percent) == (80, 100, 100)


def test_glint_on_open_water_does_not_hide_the_lake() -> None:
    # Sun glint pushes the index of water below zero, but the scene classification still sees it.
    before = window([-0.05, -0.05, 0.8], water=[True, True, False])
    result = measure_water_loss(before, window([-0.5, 0.8, 0.8]), 1)
    assert (result.before_ha, result.low_ha, result.loss_ha) == (3, 0.8, 1)


def test_unsure_shore_pixels_widen_the_range() -> None:
    # Sure loss, unsure before (0.05), unsure after (-0.05), and water that stays.
    before, after = window([0.8, 0.05, 0.8, 0.8]), window([-0.5, -0.5, -0.05, 0.8])
    result = measure_water_loss(before, after, 1)
    assert (result.low_ha, result.loss_ha) == (1, 3)  # wider than the fixed margin


def test_hidden_pixels_raise_the_estimate_but_not_the_low_bound() -> None:
    after = window([-0.5, -0.5, 0.8, 0.8], clear=[True, False, True, False])
    result = measure_water_loss(window([0.8] * 4), after, 1)
    assert (result.visible_share, result.low_ha, result.loss_ha) == (0.5, 1, 2)
    assert result.loss_percent == 50


def test_a_growing_or_missing_lake_has_no_loss() -> None:
    grown = measure_water_loss(window([0.8, -0.5]), window([0.8, 0.8]), 1)
    assert (grown.loss_ha, grown.low_ha, grown.loss_percent) == (0, 0, 0)
    assert measure_water_loss(window([-0.5]), window([-0.5]), 1).loss_percent == 0
    with pytest.raises(ValueError, match="nothing is visible"):
        measure_water_loss(window([0.8], clear=[False]), window([0.8]), 1)


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        (date(2022, 6, 1), date(2024, 6, 30), date(2022, 6, 30)),
        (date(2023, 8, 1), date(2023, 8, 31), date(2022, 8, 31)),
        (date(2023, 1, 1), date(2023, 12, 31), date(2022, 12, 31)),
        (date(2022, 3, 1), date(2024, 10, 31), date(2021, 10, 31)),
        (date(2023, 2, 1), date(2024, 2, 29), date(2023, 2, 28)),
    ],
)
def test_both_days_are_in_the_same_season(start: date, end: date, expected: date) -> None:
    assert comparison_days(start, end) == (expected, end)
