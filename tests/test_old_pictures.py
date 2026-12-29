"""Checks are kept for good, their pictures for 90 days."""

import asyncio
import os
import time
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fastapi.testclient import TestClient

from skywitness import api, card, website
from skywitness.imagery.webmap import FILES, save_mask
from skywitness.version import cache_folder
from tests.test_graph import outside_world  # noqa: F401  a fixture
from tests.test_share import checked, client  # noqa: F401  a fixture

DRAWN = ("map.json", *FILES)
OTHER = "0" * 8 + "-0000-4000-8000-" + "0" * 12


def write(folder: str, run: str, names: tuple[str, ...], days: float) -> Path:
    """Files that are this many days old."""
    place = cache_folder() / folder / run
    place.mkdir(parents=True, exist_ok=True)
    then = time.time() - days * 86400
    for name in names:
        (place / name).write_bytes(b"{}")
        os.utime(place / name, (then, then))
    return place


def names(folder: Path) -> set[str]:
    return {file.name for file in folder.iterdir()} if folder.exists() else set()


def test_only_old_pictures_are_deleted() -> None:
    old = write("maps", OTHER, (*DRAWN, "mask.npz", "timeline.json"), 91)
    new = write("maps", OTHER.replace("0", "1"), (*DRAWN, "mask.npz"), 89)
    photos = write("pictures", OTHER, ("before.jpg", "after.jpg"), 91)
    website.delete_old_pictures()
    assert names(old) == {"mask.npz", "timeline.json"}  # small, and enough to draw it again
    assert names(new) == {*DRAWN, "mask.npz"}
    assert not photos.exists()


def test_pictures_of_one_map_go_together() -> None:
    """Or the page would look for pictures that are gone."""
    folder = write("maps", OTHER, DRAWN, 91)
    write("maps", OTHER, ("map.json",), 89)
    website.delete_old_pictures()
    assert names(folder) == set(DRAWN)


def test_nothing_else_in_the_cache_is_touched() -> None:
    website.delete_old_pictures()  # without any folder
    kept = [write("maps", "notes", DRAWN, 500), write("evals", OTHER, DRAWN, 500)]
    kept.append(write("pictures", OTHER, ("mine.jpg",), 500))
    before = [names(folder) for folder in kept]
    website.delete_old_pictures()
    assert [names(folder) for folder in kept] == before


def test_an_old_check_still_opens_and_draws_its_map_again(
    client: TestClient,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run = checked(client)
    folder = write("maps", run, DRAWN, 91)
    save_mask(np.ones((2, 3), bool), folder / "mask.npz")
    before = client.get(f"/checks/{run}").json()
    website.delete_old_pictures()
    assert client.get(f"/checks/{run}").json() == before
    assert client.get("/checks").json()[0]["id"] == run
    monkeypatch.setattr(website, "make_map", lambda *_: {"drawn_ha": 6.0})
    assert client.get(f"/checks/{run}/map").json() == {"drawn_ha": 6.0}


def test_the_command_line_does_not_name_a_picture_that_is_gone(
    client: TestClient,  # noqa: F811
) -> None:
    checks = api.app.dependency_overrides[api._checks]()
    text = card.as_text(checks.get(checked(client)))
    assert "b.jpg" not in text and "deleted" in text


def test_the_server_cleans_up_every_day(monkeypatch: pytest.MonkeyPatch) -> None:
    done, waited = [], []

    def clean() -> None:
        done.append(1)
        if len(done) == 1:
            raise OSError("disk is busy")  # must not end the cleaning for good

    async def sleep(seconds: float) -> Any:
        waited.append(seconds)
        if len(waited) == 2:
            raise asyncio.CancelledError

    monkeypatch.setattr(website, "delete_old_pictures", clean)
    monkeypatch.setattr(asyncio, "sleep", sleep)
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(api._clean_every_day())
    assert len(done) == 2 and waited == [86400, 86400]
