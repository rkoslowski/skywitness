from collections.abc import Callable
from pathlib import Path

import numpy as np
import pytest
from pystac import Item

from skywitness import pipeline
from skywitness.imagery.search import acquired

WINDOWS = Path(__file__).parent / "windows"

LoadPass = Callable[[str, str], list[Item]]


@pytest.fixture(autouse=True)
def no_farm_fields(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """The land cover map is on the network."""
    if not request.node.get_closest_marker("live"):
        monkeypatch.setattr(pipeline, "read_fields", lambda _, grid: np.zeros(grid.shape, bool))


@pytest.fixture(scope="session")
def stored_pass() -> LoadPass:
    """Both tiles of one pass over the Paüls scar, read from stored windows."""

    def load(collection: str, day: str) -> list[Item]:
        items = [Item.from_file(str(path)) for path in sorted(WINDOWS.glob("*.json"))]
        chosen = [
            item
            for item in items
            if item.collection_id == collection and acquired(item).date().isoformat() == day
        ]
        assert len(chosen) == 2, "expected one item per tile"
        for item in chosen:
            for asset in item.assets.values():
                asset.href = str(WINDOWS / Path(asset.href).name)
        return chosen

    return load
