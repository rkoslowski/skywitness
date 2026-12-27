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
