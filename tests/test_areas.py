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
    result = areas.area_by_threshold(before, after)["dnbr"]
    assert (result["10"], result["27"], result["40"]) == pytest.approx((0.12, 0.08, 0.04))


def test_stored_low_bounds_match_the_low_threshold() -> None:
    # Fails if the threshold changes but the fires are not measured again.
    step = str(round(areas.LOW_DNBR * 100))
    for r in json.loads(areas.MEASURED.read_text())["fires"]:
        if "error" not in r:
            assert r["visible_ha_by"]["dnbr"][step] == pytest.approx(r["low_ha"])


def test_the_threshold_is_chosen_without_the_tested_fire() -> None:
    def record(event: str, needed: int) -> areas.Json:
        curve = {str(s): 90.0 if s >= needed else 110.0 for s in areas.STEPS}
        return {"event": event, "visible_ha_by": {"dnbr": curve}}

    records = [record("a", 28), record("b", 30), record("c", 33)]
    ems = dict.fromkeys("abc", 100.0)
    assert areas.strictest_needed(records, ems) == 33
    assert areas.held_out_hits(records, ems) == 2  # without c, 30 is chosen and c is missed
