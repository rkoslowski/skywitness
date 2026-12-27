"""The rules for claims about a region that was checked at one place. SPEC section 6."""

from typing import Any

import pytest

from skywitness.pipeline import judge

FIRE = {"claimed": 9000.0, "claimed_unit": "ha", "comparison": "about", "dried_up": False}
DRY = {"claimed": None, "claimed_unit": "percent", "comparison": None, "dried_up": True}
HALF = {"claimed": 50.0, "claimed_unit": "percent", "comparison": "about", "dried_up": False}


def verdict(claim: dict[str, Any], best: float, visible: float = 1.0) -> tuple[str, str]:
    found = {"best": best, "low": best, "high": best, "visible_share": visible}
    found |= {"unit": claim["claimed_unit"], "water": {"before_ha": 1000.0}}
    result = judge(claim | {"region": True}, found)["verdict"]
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
