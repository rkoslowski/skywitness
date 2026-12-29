"""A fire that reaches the edge of the searched area is followed further out. ADR 0026."""

from datetime import date
from typing import Any

import numpy as np
import pytest
from odc.geo.geobox import GeoBox
from test_search import item

from skywitness import pipeline
from skywitness.claims.places import widen
from skywitness.imagery.select import NoClearPass
from skywitness.imagery.window import Window, make_grid
from skywitness.measure.wildfire import NIR, SWIR

BOX = (0.47, 40.865, 0.50, 40.885)
PLACE = {"kind": "place", "bbox": list(BOX)}
CLAIM = {
    "type": "wildfire",
    "start": "2025-07-01",
    "end": "2025-07-31",
    "claimed": 3000.0,
    "claimed_unit": "ha",
    "comparison": "about",
    "dried_up": False,
}
LONG_FIRE = (-1000, 1000, 0, 15_000)  # metres from the middle: west, east, south, north
LARGER_FIRE = (13_000, 19_000, -19_000, -13_000)  # only the wider search sees it
SMALL_FIRE = (-1000, 1000, 0, 5000)


def window(grid: GeoBox, fires: tuple[tuple[int, ...], ...], clear: bool) -> Window:
    middle_x, middle_y = (np.mean(side) for side in _sides(make_grid(BOX)))
    west, north = grid.transform.c, grid.transform.f
    x = west + 20 * np.arange(grid.shape[1]) - middle_x
    y = (north - 20 * np.arange(grid.shape[0]) - middle_y)[:, None]
    burnt = np.zeros(grid.shape, bool)
    for left, right, bottom, top in fires:
        burnt |= (x >= left) & (x < right) & (y >= bottom) & (y < top)
    index = np.where(burnt, -0.3, 0.6)
    seen = np.ones(grid.shape, bool)
    if not clear:
        seen[: grid.shape[0] // 2] = False
    bands = {NIR: 0.2 * (1 + index), SWIR: 0.2 * (1 - index)}
    return Window(bands, seen, np.zeros(grid.shape, bool))


def _sides(grid: GeoBox) -> tuple[tuple[float, float], tuple[float, float]]:
    west, north = grid.transform.c, grid.transform.f
    return (west, west + 20 * grid.shape[1]), (north - 20 * grid.shape[0], north)


@pytest.fixture
def searches(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """What the images show, and every search for one."""
    world: dict[str, Any] = {"fires": (LONG_FIRE, LARGER_FIRE), "wide": "clear", "asked": []}
    passes = {
        -1: [item("before", "31TBF", "GS2A_20250620T104619_0", "05.11")],
        1: [item("after", "31TBF", "GS2A_20250809T104619_0", "05.11")],
    }

    def search(_: str, box: Any, grid: GeoBox, bands: Any, day: date, step: int) -> Any:
        wide = grid.shape[0] > 1500
        world["asked"].append((wide, day, step))
        if wide and world["wide"] == "missing":
            raise NoClearPass(day, day, hidden=True)
        clear = not wide or world["wide"] == "clear"
        return passes[step], window(grid, world["fires"] if step == 1 else (), clear)

    monkeypatch.setattr(pipeline, "nearest_clear_pass", search)
    return world


def measured() -> tuple[pipeline.Images, dict[str, Any]]:
    images, measurement, _ = pipeline.measure_whole(
        CLAIM, PLACE, pipeline.find_images(CLAIM, PLACE)
    )
    return images, measurement


def test_a_fire_at_the_edge_is_followed_further_out(searches: dict[str, Any]) -> None:
    images, found = measured()
    assert not found["cut_off"]
    assert found["best"] == pytest.approx(3000, rel=0.01)  # 2 by 15 km, not the larger fire
    assert found["elsewhere_ha"] == pytest.approx(3600, rel=0.02)
    assert found["bbox"] == list(images.bbox) == list(widen(BOX, 20.0))
    # It starts at the days of the first images, so it never takes one that was too cloudy.
    assert searches["asked"][2:] == [
        (True, date(2025, 6, 20), -1),
        (True, date(2025, 8, 9), 1),
    ]


def test_a_fire_inside_the_area_needs_no_wider_search(searches: dict[str, Any]) -> None:
    searches["fires"] = (SMALL_FIRE,)
    _, found = measured()
    assert found["best"] == pytest.approx(1000, rel=0.01) and len(searches["asked"]) == 2


@pytest.mark.parametrize("wide", ["missing", "cloudy"])
def test_the_first_result_stays_if_clouds_hide_the_wider_area(
    searches: dict[str, Any], wide: str
) -> None:
    searches["wide"] = wide
    images, found = measured()
    assert found["cut_off"] and found["bbox"] == list(images.bbox) == list(widen(BOX, 10.0))
