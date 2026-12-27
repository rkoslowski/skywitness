from collections.abc import Callable
from pathlib import Path

import pytest
from pystac import Item

from skywitness.imagery.search import acquired

WINDOWS = Path(__file__).parent / "windows"

LoadPass = Callable[[str, str], list[Item]]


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
