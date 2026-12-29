"""The rules for claims that were checked only in part. SPEC section 6."""

from typing import Any

import pytest

from skywitness.pipeline import add_other_fires, judge
from skywitness.verdict.rules import MIN_FOREST_SHARE

FIRE = {"claimed": 9000.0, "claimed_unit": "ha", "comparison": "about", "dried_up": False}
DRY = {"claimed": None, "claimed_unit": "percent", "comparison": None, "dried_up": True}
HALF = {"claimed": 50.0, "claimed_unit": "percent", "comparison": "about", "dried_up": False}


def verdict(
    claim: dict[str, Any],
    best: float,
    visible: float = 1.0,
    region: bool = True,
    forest_ha: float = 50_000.0,
) -> tuple[str, str]:
    found = {"best": best, "low": best, "high": best, "visible_share": visible}
    found |= {"unit": claim["claimed_unit"], "water": {"before_ha": 1000.0}, "forest_ha": forest_ha}
    result = judge(claim | {"region": region}, found)["verdict"]
    return result["outcome"], result["reason"]


PART = ("cannot_tell", "part_of_region")


def test_burnt_area_at_one_place_is_a_lower_limit() -> None:
    assert verdict(FIRE, 1000) == PART
    assert verdict(FIRE, 0) == PART  # it may have burnt elsewhere
    assert verdict(FIRE, 20_000) == ("contradicted", "understated")
    assert verdict(FIRE | {"comparison": "more_than"}, 20_000) == ("supported", "matches")


@pytest.mark.parametrize("claim", [DRY, HALF])
@pytest.mark.parametrize("best", [0, 50, 100])
def test_a_share_at_one_place_says_nothing_about_the_region(
    claim: dict[str, Any], best: float
) -> None:
    assert verdict(claim, best) == PART


def test_clouds_are_named_first() -> None:
    assert verdict(FIRE, 1000, 0.5) == verdict(DRY, 50, 0.5) == ("cannot_tell", "cloud_cover")


FOREST = FIRE | {"type": "forest_loss"}


@pytest.mark.parametrize("comparison", ["about", "more_than", "less_than"])
@pytest.mark.parametrize("best", [3000, 9000, 20_000])
@pytest.mark.parametrize("region", [False, True])
def test_the_size_of_a_forest_loss_is_never_judged(best, comparison, region) -> None:
    claim = FOREST | {"comparison": comparison}
    assert verdict(claim, best, region=region) == ("partly_checked", "size_not_confirmed")


@pytest.mark.parametrize("claimed", [9000.0, None])
def test_no_visible_forest_loss_refutes_nothing(claimed) -> None:
    claim = FOREST | {"claimed": claimed}
    assert verdict(claim, 0, region=False) == ("cannot_tell", "no_clear_loss")


@pytest.mark.parametrize(
    ("low", "visible", "expected"),
    [
        (5, 1.0, ("partly_checked", "size_not_confirmed")),
        (4, 1.0, ("cannot_tell", "no_clear_loss")),  # maybe nothing was lost
        (3000, 0.5, ("cannot_tell", "cloud_cover")),
    ],
)
def test_forest_loss_counts_only_if_even_the_low_bound_shows_it(low, visible, expected) -> None:
    found = {"best": 5000, "low": low, "high": 20_000, "visible_share": visible}
    found |= {"unit": "ha", "forest_ha": 100.0}
    result = judge(FOREST | {"region": False}, found)["verdict"]
    assert (result["outcome"], result["reason"]) == expected
    # The same range for a fire stays open.
    fire = judge(FIRE | {"type": "wildfire", "region": False}, found)["verdict"]
    assert fire["outcome"] == "cannot_tell"


def test_forest_loss_must_stand_out_from_the_noise_in_a_large_forest() -> None:
    claim = FOREST | {"claimed": None, "comparison": None}
    noise = 40_000 * MIN_FOREST_SHARE
    assert verdict(claim, noise / 2, region=False, forest_ha=40_000)[1] == "no_clear_loss"
    assert verdict(claim, noise * 2, region=False, forest_ha=40_000)[1] == "change_found"
    small = FOREST | {"claimed": noise / 2}
    assert verdict(small, noise * 2, region=False, forest_ha=40_000)[1] == "too_small_to_see"


NO_SIZE = FIRE | {"claimed": None, "comparison": None}
BLAME = {"names_cause": True}


@pytest.mark.parametrize(
    ("claim", "best", "expected"),
    [
        (NO_SIZE, 1000, ("partly_checked", "change_found")),
        (NO_SIZE | BLAME, 1000, ("partly_checked", "change_found")),
        (FIRE | BLAME, 9000, ("partly_checked", "cause_not_checked")),
        (DRY | BLAME, 100, ("partly_checked", "cause_not_checked")),
        # All that the claim says was checked.
        (FIRE, 9000, ("supported", "matches")),
        (DRY, 100, ("supported", "matches")),
        # Wrong in the part that was checked, so the whole claim is wrong.
        (NO_SIZE, 0, ("contradicted", "no_change_found")),
        (FIRE | BLAME, 1000, ("contradicted", "exaggerated")),
        (FIRE | BLAME, 7000, ("cannot_tell", "uncertain_measurement")),
    ],
)
def test_support_for_a_part_is_not_support_for_the_claim(
    claim: dict[str, Any], best: float, expected: tuple[str, str]
) -> None:
    assert verdict(claim, best, region=False) == expected


def test_a_change_at_one_place_in_a_region_is_also_only_a_part() -> None:
    assert verdict(NO_SIZE, 1000) == ("partly_checked", "change_found")


def fire_verdict(best: float, others: float, **claim: Any) -> tuple[str, str]:
    found = {"best": best, "low": best, "high": best, "visible_share": 1.0, "unit": "ha"}
    asked = FIRE | {"type": "wildfire"} | claim
    result = judge(
        asked, add_other_fires(asked, found | {"others_ha": others, "others_high_ha": others})
    )["verdict"]
    return result["outcome"], result["reason"]


@pytest.mark.parametrize(
    ("best", "others", "comparison", "expected"),
    [
        (1000, 0, "about", ("contradicted", "exaggerated")),
        (1000, 1000, "about", ("contradicted", "exaggerated")),  # even all together are too small
        (7000, 2000, "about", ("supported", "matches")),
        # The claim may mean only the largest one, and would then be far too large.
        (1000, 8000, "about", ("cannot_tell", "other_fires_nearby")),
        (1000, 30_000, "about", ("cannot_tell", "other_fires_nearby")),
        (1000, 8000, "more_than", ("cannot_tell", "other_fires_nearby")),
        # Other fires never weaken support, and never save a claim that is too small.
        (9000, 30_000, "about", ("supported", "matches")),
        (8000, 30_000, "about", ("supported", "matches")),
        (20_000, 30_000, "about", ("contradicted", "understated")),
        (1000, 30_000, "less_than", ("contradicted", "understated")),
    ],
)
def test_other_fires_count_only_if_the_claim_is_larger_than_the_largest(
    best: float, others: float, comparison: str, expected: tuple[str, str]
) -> None:
    claimed = 400.0 if expected[1] == "understated" and best == 1000 else 9000.0
    assert fire_verdict(best, others, comparison=comparison, claimed=claimed) == expected


def test_checks_saved_before_other_patches_were_counted_still_work() -> None:
    assert verdict(FIRE | {"type": "wildfire"}, 1000, region=False)[1] == "exaggerated"
