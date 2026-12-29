"""A lake that goes on outside its outline on today's map is followed further out. ADR 0034."""

from datetime import date
from typing import Any

import numpy as np
import pytest
from odc.geo.geobox import GeoBox
from test_search import item

from skywitness import graph, pipeline
from skywitness.claims.places import Place, widen
from skywitness.imagery.select import NoClearPass
from skywitness.imagery.window import Window, make_grid
from skywitness.measure.water import GREEN, NIR

BOX = (0.47, 40.865, 0.50, 40.885)  # about 2.5 by 2.2 km
PLACE = {"kind": "reservoir", "bbox": list(BOX)}
CLAIM = {
    "type": "water_loss",
    "start": "2023-07-01",
    "end": "2025-07-31",
    "claimed": 800.0,
    "claimed_unit": "ha",
    "comparison": "about",
    "dried_up": False,
}
# Metres from the middle: west, east, south, north.
LONG_LAKE = (-500, 500, -1000, 8000)
SHORT_LAKE = (-500, 500, -1000, 1000)
WHAT_IS_LEFT = (-500, 500, -1000, 0)
WIDE_RIVER = (-200, 200, 0, 20_000)
OTHER_LAKE = (4000, 7000, -7000, -4000)  # only the wider search sees it, and it dries up too


def window(grid: GeoBox, lakes: tuple[tuple[int, ...], ...], clear: bool) -> Window:
    first = make_grid(BOX)
    middle_x = first.transform.c + 10 * first.shape[1]
    middle_y = first.transform.f - 10 * first.shape[0]
    x = grid.transform.c + 20 * np.arange(grid.shape[1]) - middle_x
    y = (grid.transform.f - 20 * np.arange(grid.shape[0]) - middle_y)[:, None]
    wet = np.zeros(grid.shape, bool)
    for west, east, south, north in lakes:
        wet |= (x >= west) & (x < east) & (y >= south) & (y < north)
    index = np.where(wet, 0.8, -0.5)
    seen = np.ones(grid.shape, bool)
    if not clear:
        seen[: grid.shape[0] // 2] = False
    bands = {GREEN: 0.1 * (1 + index), NIR: 0.1 * (1 - index)}
    return Window(bands, seen, np.zeros(grid.shape, bool))


@pytest.fixture
def world(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    world: dict[str, Any] = {"lakes": (LONG_LAKE, OTHER_LAKE), "left": (WHAT_IS_LEFT,)}
    world |= {"wide": "clear", "asked": []}

    def search(_: str, box: Any, grid: GeoBox, bands: Any, day: date, step: int = 0) -> Any:
        wide = grid.shape[0] > 500
        world["asked"].append((wide, day, step))
        if wide and world["wide"] == "missing":
            raise NoClearPass(day, day, hidden=True)
        found = [item(str(day), "31TBF", f"GS2A_{day:%Y%m%d}T104619_0", "05.11")]
        lakes = world["lakes"] if day.year < 2025 else world["left"]
        return found, window(grid, lakes, not wide or world["wide"] == "clear")

    monkeypatch.setattr(pipeline, "closest_clear_pass", search)
    monkeypatch.setattr(pipeline, "nearest_clear_pass", search)
    return world


def measured() -> tuple[dict[str, Any], np.ndarray]:
    first = pipeline.find_images(CLAIM, PLACE)
    images, measurement, lake = pipeline.measure_whole(CLAIM, PLACE, first)
    return measurement, pipeline.drawn_pixels(CLAIM, images, lake)


def test_a_lake_at_the_edge_is_followed_and_other_lakes_do_not_count(world: dict[str, Any]) -> None:
    found, drawn = measured()
    assert found["best"] == pytest.approx(800, rel=0.02)  # 1 by 8 km
    assert not found["cut_off"] and found["bbox"] == list(widen(BOX, 10.0))
    assert drawn.sum() * 0.04 == pytest.approx(800, rel=0.02)
    assert pipeline.judge(CLAIM, found)["verdict"]["outcome"] == "supported"


def test_a_lake_inside_its_outline_needs_no_wider_search(world: dict[str, Any]) -> None:
    world["lakes"] = (SHORT_LAKE,)
    found, _ = measured()
    assert found["best"] == pytest.approx(100, rel=0.02) and not found["cut_off"]
    assert len(world["asked"]) == 2


@pytest.mark.parametrize("wide", ["missing", "cloudy"])
def test_a_part_of_a_lake_never_shows_that_a_claim_is_too_large(
    world: dict[str, Any], wide: str
) -> None:
    world["wide"] = wide
    found, _ = measured()
    assert found["cut_off"] and found["bbox"] == list(widen(BOX, 0.5))
    assert found["best"] < 200
    verdict = pipeline.judge(CLAIM, found)["verdict"]
    assert (verdict["outcome"], verdict["reason"]) == ("cannot_tell", "cut_off")


def test_a_wide_river_that_stays_full_does_not_matter(world: dict[str, Any]) -> None:
    """Only water that is gone at the edge says that more is gone behind it."""
    world["lakes"] = (SHORT_LAKE, WIDE_RIVER)
    world["left"] = (WHAT_IS_LEFT, WIDE_RIVER)
    found, _ = measured()
    assert not found["cut_off"] and len(world["asked"]) == 2


def test_a_river_that_leaves_the_window_does_not_matter(world: dict[str, Any]) -> None:
    river = (-20, 20, 0, 8000)
    world["lakes"] = (SHORT_LAKE, river)
    found, _ = measured()
    assert not found["cut_off"] and len(world["asked"]) == 2


@pytest.mark.parametrize(
    ("claimed", "unit", "dried_up", "expected"),
    [
        (50.0, "percent", False, ("cannot_tell", "cut_off")),  # the hidden part may differ
        (None, "percent", True, ("contradicted", "exaggerated")),  # there still is water
        (100.0, "ha", False, ("cannot_tell", "cut_off")),
        (30.0, "ha", False, ("contradicted", "understated")),  # the part alone lost more
    ],
)
def test_what_a_part_of_a_lake_can_show(
    world: dict[str, Any], claimed: float, unit: str, dried_up: bool, expected: tuple[str, str]
) -> None:
    claim = CLAIM | {"claimed": claimed, "claimed_unit": unit, "dried_up": dried_up}
    world["wide"] = "missing"
    first = pipeline.find_images(claim, PLACE)
    verdict = pipeline.judge(claim, pipeline.measure_whole(claim, PLACE, first)[1])["verdict"]
    assert (verdict["outcome"], verdict["reason"]) == expected


def test_a_box_marked_by_hand_is_the_lake_itself(world: dict[str, Any]) -> None:
    place = PLACE | {"kind": "marked"}
    _, found, _ = pipeline.measure_whole(CLAIM, place, pipeline.find_images(CLAIM, place))
    assert not found["cut_off"] and len(world["asked"]) == 2


def test_a_claim_about_a_lake_lists_lakes_before_dams(monkeypatch: pytest.MonkeyPatch) -> None:
    names = [Place(kind, BOX, kind, "") for kind in ("dam", "reservoir", "village", "water")]
    monkeypatch.setattr(graph, "find_places", lambda *_: list(names))

    def order(kind: str) -> list[str]:
        return [p["kind"] for p in graph._search("Lake", {"type": kind})["places"]]

    assert order("water_loss") == ["reservoir", "water", "dam", "village"]
    assert order("wildfire") == ["dam", "reservoir", "village", "water"]
