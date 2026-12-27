import numpy as np
import pytest

from evals import areas, indices
from tests.test_wildfire import window


def test_a_fall_from_sparse_ground_counts_for_more() -> None:
    # Both pixels fall by 0.2, from 0.64 and from 0.04.
    changes = areas.burn_changes(window([0.64, 0.04]), window([0.44, -0.16]))
    np.testing.assert_allclose(changes["dnbr"], [[0.2, 0.2]])
    np.testing.assert_allclose(changes["rdnbr"], [[0.25, 1.0]])
    assert changes["rbr"][0, 1] > changes["rbr"][0, 0]


def test_ground_with_an_index_of_zero_gives_a_finite_change() -> None:
    assert np.isfinite(areas.burn_changes(window([0.0]), window([-0.1]))["rdnbr"]).all()


def test_thresholds_are_chosen_around_the_reference() -> None:
    # The area falls by 10 ha per step and equals the reference of 100 ha at step 30.
    curve = {str(s): 100.0 + 10 * (30 - s) for s in areas.STEPS if s < 40} | {
        str(s): 0.0 for s in areas.STEPS if s >= 40
    }
    record = {"event": "a", "visible_share": 1.0, "visible_ha_by": {"dnbr": curve}}
    assert indices.choose([record] * 3, "dnbr", {"a": 100.0}) == (30, 30, 30)
    measured = indices.measured_at(record | {"visible_share": 0.5}, "dnbr", (30, 35, 25))
    assert (measured.best, measured.low, measured.high) == pytest.approx((200, 50, 300))
