from datetime import UTC, datetime
from types import SimpleNamespace
from typing import Any

from evals.floods import largest_extent
from evals.radar import group_radar_passes


def product(day: str, stats: dict[str, Any], status: str = "F") -> dict[str, Any]:
    return {
        "version": {"statusCode": status},
        "images": [{"acquisitionTime": f"{day}T06:00:00", "sensorName": "Sentinel-1"}],
        "stats": {name: {"None": value} for name, value in stats.items()},
    }


def test_the_maximum_over_all_maps_wins() -> None:
    maps = [
        product("2025-02-01", {"Flooded area": {"affected": 300}}),
        product("2025-02-03", {"Flooded area*": {"total": 200}}),
        product("2025-02-04", {"Maximum flood extent**": {"total": 420.5}}),
        product("2025-02-09", {"Flooded area": {"affected": 900}}, status="N"),  # not finished
    ]
    found = largest_extent(maps)
    assert found is not None
    assert found["flooded_ha"] == 420.5 and found["images"][-1][0].startswith("2025-02-04")
    assert largest_extent(maps[:1]) == {
        "flooded_ha": 300.0,
        "images": [("2025-02-01T06:00:00", "Sentinel-1")],
    }
    assert largest_extent(maps[:2]) is None  # nobody added the two up


def test_images_of_one_pass_stay_together() -> None:
    def item(hour: int, minute: int, orbit: int) -> Any:
        time = datetime(2025, 2, 1, hour, minute, tzinfo=UTC)
        return SimpleNamespace(datetime=time, properties={"sat:relative_orbit": orbit})

    passes = group_radar_passes([item(17, 0, 30), item(6, 1, 8), item(6, 0, 8)])
    assert {orbit: [len(p) for p in found] for orbit, found in passes.items()} == {8: [2], 30: [1]}
