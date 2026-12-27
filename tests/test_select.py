from datetime import date

import numpy as np
import pytest
from pystac import Item
from test_search import item

from skywitness.imagery import select
from skywitness.imagery.window import Window, make_grid

PLACE = (0.47, 40.865, 0.50, 40.885)


@pytest.fixture
def three_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    """Passes on 1, 6 and 11 July. Only 6 July is cloudy."""
    items = [
        item(f"d{d}", "31TBF", f"GS2A_202507{d}T104619_0", "05.11") for d in ("01", "06", "11")
    ]

    def read(chosen: list[Item], *_: object) -> Window:
        clear = np.array([[chosen[0].id != "d06"]])
        return Window({}, clear, np.zeros((1, 1), bool))

    monkeypatch.setattr(select, "search_items", lambda *_: items)
    monkeypatch.setattr(select, "read_window", read)


@pytest.mark.usefixtures("three_passes")
@pytest.mark.parametrize(("step", "expected"), [(-1, "d11"), (1, "d01")])
def test_takes_the_pass_closest_to_the_event(step: int, expected: str) -> None:
    items, _ = select.nearest_clear_pass("c", PLACE, make_grid(PLACE), (), date(2025, 7, 11), step)
    assert items[0].id == expected


@pytest.mark.usefixtures("three_passes")
def test_skips_cloudy_passes(monkeypatch: pytest.MonkeyPatch) -> None:
    early = select.search_items("c", PLACE, date.min, date.max)[:2]
    monkeypatch.setattr(select, "search_items", lambda *_: early)
    items, _ = select.nearest_clear_pass("c", PLACE, make_grid(PLACE), (), date(2025, 7, 7), -1)
    assert items[0].id == "d01"


def test_says_so_when_there_is_no_scene(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(select, "search_items", lambda *_: [])
    with pytest.raises(select.NoClearPass, match="No clear enough scene"):
        select.nearest_clear_pass("c", PLACE, make_grid(PLACE), (), date(2025, 7, 7), -1)


@pytest.mark.parametrize("pick", ["nearest", "closest"])
@pytest.mark.parametrize(("days", "cloudy"), [([], False), (["06"], True)])
def test_no_image_at_all_differs_from_only_cloudy_ones(
    monkeypatch: pytest.MonkeyPatch, pick: str, days: list[str], cloudy: bool
) -> None:
    passes = [item(f"d{d}", "31TBF", f"GS2A_202507{d}T104619_0", "05.11") for d in days]
    hidden = Window({}, np.array([[False]]), np.zeros((1, 1), bool))
    # Only the search before the day finds something, so `closest` has to remember it.
    monkeypatch.setattr(
        select, "search_items", lambda c, b, first, last: passes if last.day == 7 else []
    )
    monkeypatch.setattr(select, "read_window", lambda *_: hidden)
    grid, day = make_grid(PLACE), date(2025, 7, 7)
    with pytest.raises(select.NoClearPass) as error:
        if pick == "nearest":
            select.nearest_clear_pass("c", PLACE, grid, (), day, -1)
        else:
            select.closest_clear_pass("c", PLACE, grid, (), day)
    assert error.value.hidden is cloudy
    assert ("shows enough" in str(error.value)) is cloudy
