"""What the website shows on its map, without a network."""

from datetime import UTC, date, datetime
from types import SimpleNamespace
from typing import Any

import numpy as np
import pytest

from skywitness.imagery import timeline, webmap
from skywitness.imagery.window import Window, make_grid

BOX = (0.35, 40.85, 0.40, 40.90)


def test_the_mask_comes_back_as_it_was_saved(tmp_path) -> None:
    pixels = np.zeros((30, 41), dtype=bool)
    pixels[3:9, 5:40] = True
    webmap.save_mask(pixels, tmp_path / "new" / "mask.npz")
    np.testing.assert_array_equal(webmap.load_mask(tmp_path / "new" / "mask.npz"), pixels)


@pytest.fixture
def images(monkeypatch) -> list[tuple[str, ...]]:
    """Pretend images, and which bands were asked for."""
    asked: list[tuple[str, ...]] = []

    def read(items: Any, bands: tuple[str, ...], grid: Any, step: int) -> Window:
        asked.append(bands)
        value = np.full(grid.shape, 0.2)
        ones = np.ones(grid.shape, dtype=bool)
        return Window({band: value for band in bands}, ones, ~ones)

    monkeypatch.setattr(webmap, "together", read)
    monkeypatch.setattr(webmap, "LONGEST_SIDE_PX", 200)
    monkeypatch.setattr(webmap, "find_items", lambda collection, ids: ids)
    return asked


def test_a_finished_check_gets_its_map(tmp_path, images) -> None:
    pixels = np.zeros(make_grid(BOX).shape, dtype=bool)
    pixels[50:100, 60:160] = True
    measurement = {
        "bbox": list(BOX),
        "collection": "s2",
        "resolution_m": 20,
        "before": {"ids": ["a"]},
        "after": {"ids": ["b"]},
    }
    shown = webmap.make_map(measurement, ("swir22", "nir08", "green"), pixels, tmp_path)
    names = {"before.webp", "after.webp", "view_before.webp", "view_after.webp"}
    assert {f.name for f in tmp_path.iterdir()} == names | {"measured.png", "small.webp"}
    assert images == [("red", "green", "blue", "swir22", "nir08")] * 2  # green is read once
    assert shown["drawn_ha"] == 50 * 100 * 0.04
    west, south, east, north = shown["area"]
    assert BOX[0] < west < shown["middle"][0] < east < BOX[2]
    assert BOX[1] < south < shown["middle"][1] < north < BOX[3]


def test_a_check_that_found_nothing_still_gets_a_map(tmp_path, images) -> None:
    pixels = np.zeros(make_grid(BOX).shape, dtype=bool)
    measurement = {
        "bbox": list(BOX),
        "collection": "s2",
        "resolution_m": 20,
        "before": {"ids": ["a"]},
        "after": {"ids": ["b"]},
    }
    shown = webmap.make_map(measurement, ("swir22", "nir08", "red"), pixels, tmp_path)
    assert shown["drawn_ha"] == 0
    assert shown["middle"] == pytest.approx([0.375, 40.875], abs=0.001)


def test_the_timeline_has_one_entry_for_each_day(monkeypatch) -> None:
    def item(day: int, share: float) -> Any:
        return SimpleNamespace(datetime=datetime(2025, 7, day, 10, tzinfo=UTC), share=share)

    passes = [[item(1, 0.2)], [item(6, 0.97)], [item(6, 0.4)], [item(11, 0.85)]]
    monkeypatch.setattr(timeline, "search_items", lambda *_: [1])
    monkeypatch.setattr(timeline, "group_passes", lambda _: passes)
    monkeypatch.setattr(timeline, "seen", lambda items, _: items[0].share)
    days = timeline.clear_days("s2", BOX, date(2025, 7, 1), date(2025, 7, 31))
    assert days == [
        {"day": "2025-07-01", "visible_share": 0.2},
        {"day": "2025-07-06", "visible_share": 0.97},
        {"day": "2025-07-11", "visible_share": 0.85},
    ]
