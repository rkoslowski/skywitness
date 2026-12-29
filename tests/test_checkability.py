"""The checkability gate. SPEC section 4 and ADR 0013."""

import json
from datetime import date
from typing import Any

import pytest

from evals.uncheckable import fixed_claims, path, read_events, searched_days
from skywitness.claims.checkability import check_claim_and_place, covered_share, lasted_days
from skywitness.claims.places import Place, widen

LAKE: dict[str, Any] = {
    "type": "water_loss",
    "start": "2022-06-01",
    "end": "2024-06-30",
    "claimed": 40.0,
    "claimed_unit": "percent",
    "dried_up": False,
    "lasted_days": None,
}
FIRE = LAKE | {"type": "wildfire", "claimed": 5000.0, "claimed_unit": "ha"}
# About 1.1 by 1.1 km near the equator, so 124 ha.
RESERVOIR = {"bbox": [10.0, 0.0, 10.01, 0.01], "kind": "reservoir", "source": "relation/1"}
VILLAGE = {"bbox": [0.35, 40.85, 0.47, 40.95], "kind": "village", "source": "relation/2"}


def reason(claim: dict[str, Any], place: dict[str, Any]) -> str | None:
    stop = check_claim_and_place(claim, place)
    if stop is None:
        return None
    assert stop.outcome == "cannot_tell" and stop.message.endswith(".")
    return stop.reason


def test_ordinary_claims_pass() -> None:
    assert reason(FIRE, VILLAGE) is None
    assert reason(LAKE, RESERVOIR) is None


@pytest.mark.parametrize("topic", [FIRE, LAKE | {"claimed_unit": "ha"}])
@pytest.mark.parametrize(("size", "expected"), [(4.9, "too_small_to_see"), (5.0, None)])
def test_a_claimed_area_needs_five_hectares(
    topic: dict[str, Any], size: float, expected: str | None
) -> None:
    assert reason(topic | {"claimed": size}, VILLAGE) == expected


@pytest.mark.parametrize(
    ("change", "expected"),
    [
        ({"claimed": 4.0}, "too_small_to_see"),  # 4% of at most 124 ha is under 5 ha
        ({"claimed": 5.0}, None),
        ({"claimed": None, "dried_up": True}, None),
        ({"claimed": None, "claimed_unit": "ha"}, None),  # no size given
    ],
)
def test_a_share_is_compared_with_the_box_of_the_lake(
    change: dict[str, Any], expected: str | None
) -> None:
    assert reason(LAKE | change, RESERVOIR) == expected


@pytest.mark.parametrize("change", [{}, {"claimed": None, "dried_up": True}, {"claimed": None}])
def test_a_pond_is_too_small_whatever_happened_to_it(change: dict[str, Any]) -> None:
    pond = RESERVOIR | {"bbox": [10.0, 0.0, 10.001, 0.002]}  # 2.5 ha
    assert reason(LAKE | change, pond) == "too_small_to_see"


@pytest.mark.parametrize("change", [{"source": "user"}, {"kind": "village"}])
def test_only_a_lake_from_the_map_tells_how_large_it_can_be(change: dict[str, Any]) -> None:
    # A box marked by hand can be a single point, and a village is not the outline of its lake.
    point = RESERVOIR | {"bbox": [10.0, 0.0, 10.0, 0.0]}
    assert reason(LAKE | {"claimed": 1.0}, point | change) is None


@pytest.mark.parametrize(("days", "expected"), [(2, "too_brief"), (4.9, "too_brief"), (5, None)])
def test_a_lake_state_needs_five_days(days: float, expected: str | None) -> None:
    assert reason(LAKE | {"lasted_days": days}, RESERVOIR) == expected


def test_a_short_fire_leaves_a_scar_that_lasts() -> None:
    assert reason(FIRE | {"lasted_days": 1}, VILLAGE) is None


def test_checks_saved_before_the_gate_still_go_on() -> None:
    old = {k: v for k, v in LAKE.items() if k != "lasted_days"}
    assert reason(old, RESERVOIR) is None


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [
        ("1985-08-01", "1985-08-31", "before_archive"),  # compared with August 1984
        ("1986-08-01", "1986-08-31", None),
        ("1985-08-01", "1986-08-31", None),
    ],
)
def test_the_image_before_must_be_in_the_archive(
    start: str, end: str, expected: str | None
) -> None:
    dates = {"start": start, "end": end}
    assert reason(LAKE | dates, RESERVOIR) == expected
    assert reason(FIRE | dates, VILLAGE) is None


@pytest.mark.parametrize(
    ("text", "days"),
    [
        ("The lake was dry for two days in June 2023.", 2),
        ("The lake was dry for only 3 days.", 3),
        ("The lake ran dry for 36 hours.", 1.5),
        ("It lasted a week.", 7),
        ("The lake was empty for a single day.", 1),
        ("The lake was empty for about two weeks.", 14),
        ("The lake was dry for five years.", 1825),
        ("The lake briefly dried up.", 1),
        # Two lengths: the longer one, so that a claim is not stopped by mistake.
        ("After no rain for two days the lake was dry for three weeks.", 21),
        # The state may have lasted longer.
        ("The lake was dry for more than two days.", None),
        ("The lake was dry for at least 3 days.", None),
        # How fast it happened, not how long it lasted.
        ("The lake lost half its water in two days.", None),
        ("The lake shrank by 40% between June 2022 and June 2024.", None),
        ("The lake is dry for the first time in 20 years.", None),
        ("The lake lost 400 hectares in 3 days.", None),
    ],
)
def test_how_long_a_state_lasted(text: str, days: float | None) -> None:
    assert lasted_days(text) == (None if days is None else pytest.approx(days))


def test_covered_share() -> None:
    named = (10.0, 0.0, 11.0, 1.0)
    assert covered_share(named, named) == 1
    assert covered_share((9.0, -1.0, 12.0, 2.0), named) == 1
    assert covered_share((10.0, 0.0, 10.5, 1.0), named) == pytest.approx(0.5)
    assert covered_share((20.0, 0.0, 21.0, 1.0), named) == 0
    point = (10.2, 0.2, 10.2, 0.2)
    assert covered_share(named, point) == 1 and covered_share((20, 0, 21, 1), point) == 0


def test_a_village_is_only_a_part_of_a_place_just_under_80_km() -> None:
    county = Place("County", (0.0, 40.0, 0.9, 40.7), "county", "relation/3")
    assert 70 < county.size_km < 80
    village = widen((0.4, 40.3, 0.45, 40.35), 10)
    assert 0 < covered_share(village, county.bbox) < 0.5


def test_committed_dev_claims_match_the_generator() -> None:
    """Without the cloudy ones, which need the network."""
    stored = json.loads(path("dev").read_text())
    made = fixed_claims(read_events("dev"), "dev")
    assert made == [c for c in stored if c["variant"] != "cloud_cover"]
    assert all("{" not in c["text"] for c in stored)


def test_cloudy_claims_look_where_the_pipeline_looks() -> None:
    end = date(2023, 11, 30)
    assert searched_days("wildfire", end) == (end, date(2023, 12, 30))
    assert searched_days("water_loss", end) == (date(2023, 10, 31), date(2023, 12, 30))


def test_set_b_is_split_by_place_and_has_the_planned_size() -> None:
    """Looks only at sizes and places. A failure must never print a test claim."""
    halves = {name: json.loads(path(name).read_text()) for name in ("dev", "test")}
    places = {name: {c["event"] for c in claims} for name, claims in halves.items()}
    assert places["dev"].isdisjoint(places["test"])
    for name, claims in halves.items():
        known = {e["name"] for found in read_events(name).values() for e in found}
        assert len(claims) == 40 and places[name] <= known
        assert {c["verdict"] for c in claims} == {"cannot_tell"}


def test_forest_claims_need_an_image_from_the_year_before() -> None:
    claim = FIRE | {"type": "forest_loss", "start": "2017-01-01", "end": "2017-12-31"}
    town = {"kind": "town", "source": "map", "bbox": [15.0, 60.0, 15.1, 60.1]}
    assert (stop := check_claim_and_place(claim, town)) and stop.reason == "before_archive"
    assert check_claim_and_place(claim | {"start": "2018-01-01", "end": "2018-12-31"}, town) is None
    tiny = claim | {"start": "2018-01-01", "end": "2018-12-31", "claimed": 2.0}
    assert (stop := check_claim_and_place(tiny, town)) and stop.reason == "too_small_to_see"
