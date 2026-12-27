"""The rules for claims that were checked only in part. SPEC section 6."""

from typing import Any

import pytest

from skywitness.pipeline import judge

FIRE = {"claimed": 9000.0, "claimed_unit": "ha", "comparison": "about", "dried_up": False}
DRY = {"claimed": None, "claimed_unit": "percent", "comparison": None, "dried_up": True}
HALF = {"claimed": 50.0, "claimed_unit": "percent", "comparison": "about", "dried_up": False}


def verdict(
    claim: dict[str, Any], best: float, visible: float = 1.0, region: bool = True
) -> tuple[str, str]:
    found = {"best": best, "low": best, "high": best, "visible_share": visible}
    found |= {"unit": claim["claimed_unit"], "water": {"before_ha": 1000.0}}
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
