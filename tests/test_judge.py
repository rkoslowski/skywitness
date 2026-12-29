"""The rules for claims that were checked only in part. SPEC section 6."""

from typing import Any

import pytest

from skywitness.pipeline import judge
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


@pytest.mark.parametrize(
    ("best", "comparison", "expected"),
    [
        (9000, "about", ("supported", "matches")),
        (3000, "about", ("contradicted", "exaggerated")),
        # There is often more than one clearing around a place, and the claim may mean one of them.
        (20_000, "about", ("partly_checked", "more_than_claimed")),
        (20_000, "less_than", ("partly_checked", "more_than_claimed")),
        (20_000, "more_than", ("supported", "matches")),
    ],
)
def test_a_forest_claim_may_be_about_a_part_of_all_the_loss(best, comparison, expected) -> None:
    claim = FOREST | {"comparison": comparison}
    assert verdict(claim, best, region=False) == expected


@pytest.mark.parametrize(
    ("low", "region", "visible", "expected"),
    [
        (3000, False, 1.0, ("partly_checked", "size_not_confirmed")),
        (4, False, 1.0, ("cannot_tell", "uncertain_measurement")),  # maybe nothing was lost
        (3000, True, 1.0, PART),
        (3000, False, 0.5, ("cannot_tell", "cloud_cover")),
    ],
)
def test_clear_forest_loss_of_an_unclear_size(low, region, visible, expected) -> None:
    found = {"best": 5000, "low": low, "high": 20_000, "visible_share": visible}
    found |= {"unit": "ha", "forest_ha": 100.0}
    result = judge(FOREST | {"region": region}, found)["verdict"]
    assert (result["outcome"], result["reason"]) == expected
    # The same range for a fire stays open.
    fire = judge(FIRE | {"type": "wildfire", "region": False}, found)["verdict"]
    assert fire["outcome"] == "cannot_tell"


def test_forest_loss_must_stand_out_from_the_noise_in_a_large_forest() -> None:
    claim = FOREST | {"claimed": None, "comparison": None}
    noise = 40_000 * MIN_FOREST_SHARE
    assert verdict(claim, noise / 2, region=False, forest_ha=40_000)[1] == "no_change_found"
    assert verdict(claim, noise * 2, region=False, forest_ha=40_000)[1] == "change_found"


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


@pytest.mark.parametrize(
    ("best", "forest_ha", "expected"),
    [
        # The map is from the year 2000. Forest that grew later is not on it.
        (0, 8999, ("cannot_tell", "more_than_forest_map")),
        (3000, 8999, ("cannot_tell", "more_than_forest_map")),
        (0, 9000, ("contradicted", "no_change_found")),
        (3000, 9000, ("contradicted", "exaggerated")),
        (8000, 8999, ("supported", "matches")),  # a loss that was seen still counts
    ],
)
def test_a_forest_map_that_is_too_small_cannot_refute_a_claim(best, forest_ha, expected) -> None:
    assert verdict(FOREST, best, region=False, forest_ha=forest_ha) == expected
    assert verdict(FOREST | BLAME, best, region=False, forest_ha=forest_ha)[0] != "supported"


def test_clouds_are_named_before_a_small_forest_map() -> None:
    assert verdict(FOREST, 0, 0.5, region=False, forest_ha=1)[1] == "cloud_cover"


def test_a_change_at_one_place_in_a_region_is_also_only_a_part() -> None:
    assert verdict(NO_SIZE, 1000) == ("partly_checked", "change_found")


def fire_verdict(best: float, elsewhere: float, **claim: Any) -> tuple[str, str]:
    found = {"best": best, "low": best, "high": best, "visible_share": 1.0, "unit": "ha"}
    result = judge(FIRE | {"type": "wildfire"} | claim, found | {"elsewhere_ha": elsewhere})
    return result["verdict"]["outcome"], result["verdict"]["reason"]


@pytest.mark.parametrize(
    ("best", "elsewhere", "comparison", "expected"),
    [
        (1000, 0, "about", ("contradicted", "exaggerated")),
        (1000, 1000, "about", ("contradicted", "exaggerated")),  # even all together are too small
        (1000, 8000, "about", ("cannot_tell", "other_fires_nearby")),
        (1000, 30_000, "about", ("cannot_tell", "other_fires_nearby")),
        (1000, 8000, "more_than", ("cannot_tell", "other_fires_nearby")),
        # Other patches never weaken support, and never save a claim that is too small.
        (9000, 30_000, "about", ("supported", "matches")),
        (20_000, 30_000, "about", ("contradicted", "understated")),
        (1000, 30_000, "less_than", ("contradicted", "understated")),
    ],
)
def test_other_burnt_patches_can_only_open_a_claim_that_seems_too_large(
    best: float, elsewhere: float, comparison: str, expected: tuple[str, str]
) -> None:
    claimed = 400.0 if expected[1] == "understated" and best == 1000 else 9000.0
    assert fire_verdict(best, elsewhere, comparison=comparison, claimed=claimed) == expected


def test_no_large_fire_does_not_rule_out_several_small_ones() -> None:
    small = {"claimed": 20.0}
    assert fire_verdict(4, 0, **small) == ("contradicted", "no_change_found")
    assert fire_verdict(4, 15, **small) == ("cannot_tell", "other_fires_nearby")


def test_checks_saved_before_other_patches_were_counted_still_work() -> None:
    assert verdict(FIRE | {"type": "wildfire"}, 1000, region=False)[1] == "exaggerated"
