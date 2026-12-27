import json
from datetime import date

import pytest

from evals import areas
from tests.test_wildfire import window

FIRE = {"code": "EMSR812", "start": "2025-07-07", "map_day": "2025-07-13"}


def test_dates_stay_outside_the_fire() -> None:
    assert areas.search_days(FIRE, "map") == (date(2025, 7, 6), date(2025, 7, 13))
    assert areas.search_days(FIRE, "claim") == (date(2025, 6, 30), date(2025, 7, 31))


def test_only_development_fires_are_used() -> None:
    allowed = {f["code"] for f in areas.dev_fires()}
    assert {f["split"] for f in areas.dev_fires()} == {"dev"}
    stored = json.loads(areas.MEASURED.read_text())["fires"]
    for rule in areas.DATE_RULES:
        assert {r["event"] for r in stored if r["dates"] == rule} == allowed


def test_area_by_threshold_skips_water_and_hidden_pixels() -> None:
    before = window([0.6] * 5, water=[False, False, False, True, False])
    after = window([0.1, 0.32, 0.49, 0.1, 0.1], clear=[True] * 4 + [False])
    result = areas.area_by_threshold(before, after)
    assert (result["10"], result["27"], result["40"]) == pytest.approx((0.12, 0.08, 0.04))


def test_stored_low_bounds_match_the_main_threshold() -> None:
    # Fails if the threshold changes but the fires are not measured again.
    step = str(round(areas.BURNT_DNBR * 100))
    for r in json.loads(areas.MEASURED.read_text())["fires"]:
        if "error" not in r:
            assert r["visible_ha_by_dnbr"][step] == pytest.approx(r["low_ha"])


@pytest.mark.parametrize(
    ("claimed", "low", "high", "expected"),
    [
        (1000, 900, 1200, "supported"),
        (1300, 900, 1200, "cannot_tell"),  # the estimate itself is in the undecided band
        (2000, 900, 1200, "contradicted"),
        (1000, 600, 1200, "cannot_tell"),  # the low bound says exaggerated
        (1000, 700, 1200, "supported"),  # the low bound is only unclear
        (400, 900, 2500, "contradicted"),
        (2000, 900, 2000, "cannot_tell"),  # the high bound says supported
        (400, 280, 1200, "cannot_tell"),  # a value between low and estimate says supported
    ],
)
def test_a_bound_that_says_the_opposite_gives_cannot_tell(
    claimed: float, low: float, high: float, expected: str
) -> None:
    assert areas.verdict(claimed, 1000, low, high) == expected


def test_a_wider_range_never_makes_the_verdict_more_confident() -> None:
    for claimed in range(100, 3000, 50):
        lower = [areas.verdict(claimed, 1000, low, 1000) for low in range(1000, 0, -20)]
        higher = [areas.verdict(claimed, 1000, 1000, high) for high in range(1000, 9000, 20)]
        for answers in (lower, higher):
            if "cannot_tell" in answers:
                assert set(answers[answers.index("cannot_tell") :]) == {"cannot_tell"}


def test_the_threshold_is_chosen_without_the_tested_fire() -> None:
    def record(event: str, needed: int) -> areas.Json:
        curve = {str(s): 90.0 if s >= needed else 110.0 for s in areas.STEPS}
        return {"event": event, "visible_ha_by_dnbr": curve}

    records = [record("a", 28), record("b", 30), record("c", 33)]
    ems = dict.fromkeys("abc", 100.0)
    assert areas.strictest_needed(records, ems) == 33
    assert areas.held_out_hits(records, ems) == 2  # without c, 30 is chosen and c is missed
