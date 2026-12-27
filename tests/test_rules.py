"""One test for every row and boundary of SPEC section 6."""

import numpy as np
import pytest

from skywitness.verdict.rules import MIN_CHANGE_HA, Measured, Verdict, decide


def exact(value: float, visible_share: float = 1.0) -> Measured:
    return Measured(value, value, value, visible_share)


def outcome(claimed: float | None, comparison: str | None, measured: Measured) -> tuple[str, str]:
    verdict = decide(claimed, comparison, measured, MIN_CHANGE_HA)
    return verdict.outcome, verdict.reason


UNSURE = ("cannot_tell", "uncertain_measurement")
MATCH = ("supported", "matches")
TOO_LOW = ("contradicted", "understated")
TOO_HIGH = ("contradicted", "exaggerated")


# 1,000 ha are measured, so the ratio is the claim divided by 1,000.
@pytest.mark.parametrize(
    ("claimed", "about", "more_than", "less_than"),
    [
        (100, TOO_LOW, MATCH, TOO_LOW),
        (499, TOO_LOW, MATCH, TOO_LOW),
        (500, UNSURE, MATCH, UNSURE),
        (749, UNSURE, MATCH, UNSURE),
        (750, MATCH, MATCH, MATCH),
        (1000, MATCH, MATCH, MATCH),
        (1250, MATCH, MATCH, MATCH),
        (1251, UNSURE, UNSURE, MATCH),
        (1500, UNSURE, UNSURE, MATCH),
        (1501, TOO_HIGH, TOO_HIGH, MATCH),
        (9000, TOO_HIGH, TOO_HIGH, MATCH),
    ],
)
def test_ratio_rows(
    claimed: float, about: tuple[str, str], more_than: tuple[str, str], less_than: tuple[str, str]
) -> None:
    measured = exact(1000)
    assert outcome(claimed, "about", measured) == about
    assert outcome(claimed, "more_than", measured) == more_than
    assert outcome(claimed, "less_than", measured) == less_than


def test_no_number() -> None:
    assert outcome(None, None, exact(5)) == MATCH
    assert outcome(None, None, exact(4.99)) == ("contradicted", "no_change_found")
    assert outcome(None, None, Measured(6, 4, 8, 1)) == UNSURE
    assert outcome(None, None, Measured(4, 0, 5, 1)) == UNSURE


@pytest.mark.parametrize("comparison", ["about", "more_than", "less_than"])
def test_nothing_changed_contradicts_every_size(comparison: str) -> None:
    assert outcome(100, comparison, exact(0)) == ("contradicted", "no_change_found")


@pytest.mark.parametrize(
    ("claimed", "low", "high", "expected"),
    [
        (1000, 667, 2000, MATCH),  # both ends are only just not the opposite
        (1000, 666, 2000, UNSURE),  # the low end says exaggerated
        (1000, 667, 2001, UNSURE),  # the high end says understated
        (1600, 1000, 1279, TOO_HIGH),
        (1600, 1000, 1280, UNSURE),  # the high end says it matches
        (400, 534, 1000, TOO_LOW),
        (400, 533, 1000, UNSURE),  # the low end says it matches
        (400, 280, 1000, UNSURE),  # neither end matches, but 400 lies between them
        (2000, 1000, 9000, UNSURE),
    ],
)
def test_a_range_that_allows_the_opposite_is_uncertain(
    claimed: float, low: float, high: float, expected: tuple[str, str]
) -> None:
    assert outcome(claimed, "about", Measured(1000, low, high, 1)) == expected


@pytest.mark.parametrize("comparison", ["about", "more_than", "less_than"])
def test_a_wider_range_never_makes_the_verdict_more_confident(comparison: str) -> None:
    for claimed in range(50, 3000, 50):
        ranges = (
            [Measured(1000, low, 1000, 1) for low in range(1000, -1, -20)],
            [Measured(1000, 1000, high, 1) for high in range(1000, 9000, 20)],
        )
        for widening in ranges:
            answers = [outcome(claimed, comparison, measured) for measured in widening]
            if UNSURE in answers:
                assert set(answers[answers.index(UNSURE) :]) == {UNSURE}


def test_cloud_wins_over_every_ratio() -> None:
    for claimed in (None, 100, 1000, 9000):
        assert outcome(claimed, "about", exact(1000, 0.799)) == ("cannot_tell", "cloud_cover")
        assert outcome(claimed, "about", exact(1000, 0.80)) != ("cannot_tell", "cloud_cover")
    assert outcome(None, None, exact(0, 0.5)) == ("cannot_tell", "cloud_cover")


def test_a_claim_below_the_smallest_change_cannot_be_checked() -> None:
    assert outcome(4.9, "about", exact(1000)) == ("cannot_tell", "too_small_to_see")
    assert outcome(5, "about", exact(5)) == MATCH


def test_confidence_falls_with_doubts() -> None:
    assert decide(1000, "about", Measured(1000, 900, 1100, 1), 5) == Verdict(
        "supported", "matches", "high"
    )
    wide, cloudy = Measured(1000, 700, 1100, 1), Measured(1000, 900, 1100, 0.94)
    assert decide(1000, "about", wide, 5).confidence == "medium"
    assert decide(1000, "about", cloudy, 5).confidence == "medium"
    assert decide(1000, "about", Measured(1000, 700, 1100, 0.9), 5).confidence == "low"
    assert decide(1300, "about", exact(1000), 5).confidence is None
    # numpy numbers compare to numpy booleans, which do not add up like Python ones.
    assert decide(1000, "about", exact(1000, np.float64(0.9)), 5).confidence == "medium"


def test_bounds_in_the_wrong_order_are_an_error() -> None:
    with pytest.raises(ValueError, match="between its bounds"):
        decide(1000, "about", Measured(1000, 1100, 1200, 1), 5)


# At least 900 ha burnt, and an unknown part lies outside the images.
@pytest.mark.parametrize(
    ("claimed", "comparison", "expected"),
    [
        (9000, "about", ("cannot_tell", "cut_off")),
        (9000, "more_than", ("cannot_tell", "cut_off")),
        (1000, "about", ("cannot_tell", "cut_off")),  # it may be much larger
        (9000, "less_than", ("cannot_tell", "cut_off")),
        (400, "about", TOO_LOW),  # too small, however large the rest is
        (400, "less_than", TOO_LOW),
        (400, "more_than", MATCH),
        (None, None, MATCH),
    ],
)
def test_a_cut_off_change_is_only_a_lower_limit(
    claimed: float | None, comparison: str | None, expected: tuple[str, str]
) -> None:
    measured = Measured(1000, 900, 1100, 1, cut_off=True)
    assert outcome(claimed, comparison, measured) == expected


def test_clouds_come_before_a_cut_off_change() -> None:
    measured = Measured(1000, 900, 1100, 0.5, cut_off=True)
    assert outcome(9000, "about", measured) == ("cannot_tell", "cloud_cover")
