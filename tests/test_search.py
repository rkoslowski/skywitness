import socket
import threading
from datetime import UTC, date, datetime

import pytest
from pystac import Item

from skywitness.imagery import search
from skywitness.imagery.search import group_passes


def item(name: str, tile: str, datatake: str, baseline: str, generated: str = "2025") -> Item:
    when = datetime.strptime(datatake.split("_")[1], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
    properties = {
        "grid:code": f"MGRS-{tile}",
        "s2:datatake_id": f"{datatake}_N{baseline}",
        "s2:processing_baseline": baseline,
        "s2:generation_time": generated,
    }
    return Item(name, None, None, when, properties)


def ids(groups: list[list[Item]]) -> list[list[str]]:
    return [[i.id for i in group] for group in groups]


def test_one_pass_processed_twice_keeps_the_newest_processing() -> None:
    # Real case: tile 29TNE on 7 August 2021.
    old = item("old", "29TNE", "GS2B_20210807T112119_023086", "03.01")
    new = item("new", "29TNE", "GS2B_20210807T112119_023086", "05.00")
    assert ids(group_passes([old, new])) == ids(group_passes([new, old])) == [["new"]]


def test_a_silent_image_search_is_a_service_that_did_not_answer(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(search, "TIMEOUT_S", 0.1)
    with socket.create_server(("127.0.0.1", 0)) as silent:
        monkeypatch.setattr(
            search, "EARTH_SEARCH_URL", f"http://127.0.0.1:{silent.getsockname()[1]}"
        )
        end = threading.Timer(2, silent.close)  # without a time limit, this would never end
        end.start()
        with pytest.raises(ConnectionError):
            search.search_items("any", (0, 0, 1, 1), date(2025, 1, 1), date(2025, 1, 2))
        end.cancel()


def test_same_version_keeps_the_latest_file() -> None:
    first = item("first", "29TNE", "GS2B_20210807T112119_023086", "05.00", "2023-01-01")
    second = item("second", "29TNE", "GS2B_20210807T112119_023086", "05.00", "2024-01-01")
    assert ids(group_passes([second, first])) == [["second"]]


def test_two_satellites_seconds_apart_are_two_passes() -> None:
    # Real case: tile 31SEA on 29 November 2024.
    a = item("a", "31SEA", "GS2A_20241129T103401_049297", "05.11")
    c = item("c", "31SEA", "GS2C_20241129T103511_001222", "05.11")
    assert ids(group_passes([c, a])) == [["a"], ["c"]]


def test_two_tiles_of_one_pass_stay_together() -> None:
    west = item("west", "30TYL", "GS2B_20250628T104619_043406", "05.11")
    east = item("east", "31TBF", "GS2B_20250628T104619_043406", "05.11")
    assert ids(group_passes([west, east])) == [["east", "west"]]
