import numpy as np
import pytest

from skywitness.imagery.window import Window
from skywitness.measure.wildfire import NIR, SWIR, burn_index, measure_burnt_area


def window(nbr: list[float], clear: list[bool] | None = None, water: list[bool] | None = None):
    """A one-row window with the wanted burn index: NIR + SWIR is always 0.4."""
    index = np.array([nbr])
    return Window(
        bands={NIR: 0.2 * (1 + index), SWIR: 0.2 * (1 - index)},
        clear=np.array([clear or [True] * len(nbr)]),
        water=np.array([water or [False] * len(nbr)]),
    )


def test_burn_index() -> None:
    np.testing.assert_allclose(burn_index(window([0.6, -0.2])), [[0.6, -0.2]])


def test_burn_index_without_light_is_nan() -> None:
    dark = Window(
        {NIR: np.zeros((1, 1)), SWIR: np.zeros((1, 1))}, np.ones((1, 1)), np.zeros((1, 1))
    )
    assert np.isnan(burn_index(dark)).all()


def test_thresholds_set_the_area_and_both_bounds() -> None:
    # Falls of 0.50, 0.31, 0.29, 0.28, 0.26, 0.11 and 0.09, around 0.30, 0.27 and 0.10.
    after = window([0.1, 0.29, 0.31, 0.32, 0.34, 0.49, 0.51])
    result = measure_burnt_area(window([0.6] * 7), after, 1.0)
    assert (result.low_ha, result.area_ha, result.high_ha) == (2, 4, 6)
    assert result.visible_share == 1


def test_hidden_pixels_raise_the_estimate_but_not_the_low_bound() -> None:
    after = window([0.0, 0.0, 0.6, 0.6], clear=[True, False, True, False])
    result = measure_burnt_area(window([0.6] * 4), after, 1.0)
    assert result.visible_share == 0.5
    assert (result.low_ha, result.area_ha, result.high_ha) == (1, 2, 2)


def test_water_cannot_burn() -> None:
    before = window([0.6, 0.6], water=[True, False])
    assert measure_burnt_area(before, window([0.0, 0.0]), 1.0).area_ha == 1


def test_nothing_visible_is_an_error() -> None:
    with pytest.raises(ValueError, match="nothing is visible"):
        measure_burnt_area(window([0.6], clear=[False]), window([0.0]), 1.0)
