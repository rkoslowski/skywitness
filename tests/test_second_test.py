"""How the events of the second test set are chosen. Made-up events only."""

from typing import Any

from evals.second_test import PER_EMERGENCY, overlaps, usable_maps


def area(number: int, west: float, burnt_ha: float = 500, day: str = "2024-08-05") -> Any:
    ring = f"{west} 40, {west + 0.1} 40, {west + 0.1} 40.1, {west} 40.1, {west} 40"
    product = {
        "type": "GRA",
        "version": {"statusCode": "F"},
        "images": [{"acquisitionTime": f"{day}T10:00:00"}],
        "stats": {"Burnt area": {"None": {"total": burnt_ha}}},
    }
    return {"name": f"Village {number}", "extent": f"POLYGON(({ring}))", "products": [product]}


def emergency(*areas: Any, countries: int = 1) -> Any:
    event = {"code": "EMSR1", "eventTime": "2024-08-01T00:00:00", "aois": list(areas)}
    return {"results": [event | {"countries": [{"name": "Spain"}] * countries}]}


def names(answer: Any) -> set[str]:
    return {fire["place"] for fire in usable_maps(answer)}


def test_each_map_becomes_a_fire_of_the_same_group() -> None:
    fires = usable_maps(emergency(area(1, 1.0), area(2, 2.0)))
    assert [fire["code"] for fire in fires] == ["EMSR1-1", "EMSR1-2"]
    assert {fire["group"] for fire in fires} == {"EMSR1"}


def test_maps_that_touch_or_say_too_little_are_left_out() -> None:
    small, late = area(3, 3.0, burnt_ha=20), area(4, 4.0, day="2024-10-01")
    assert names(emergency(area(1, 1.0), area(2, 1.05), small, late, area(5, 5.0))) == {"Village 5"}
    assert names(emergency(area(1, 1.0), countries=2)) == set()


def test_no_emergency_dominates_the_test() -> None:
    many = emergency(*(area(n, float(n)) for n in range(1, 9)))
    assert len(usable_maps(many)) == PER_EMERGENCY
    assert usable_maps(many) == usable_maps(many)  # the same choice every time


def test_places_of_the_earlier_sets_are_left_out() -> None:
    known = [(1.0, 1.0, 1.1, 1.1)]
    assert overlaps((1.05, 1.05, 1.2, 1.2), known, 0)
    assert overlaps((1.3, 1.0, 1.3, 1.0), known, 0.25)
    assert not overlaps((1.5, 1.0, 1.5, 1.0), known, 0.25)
