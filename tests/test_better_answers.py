"""Short changes and Landsat. ADR 0030 and 0031."""

from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from pystac import Item
from test_search import item

from skywitness import card, pipeline, website
from skywitness.claims.scope import first_day, names_a_span
from skywitness.imagery import webmap
from skywitness.imagery.offset import to_reflectance
from skywitness.imagery.search import LANDSAT, group_passes, usable_landsat
from skywitness.imagery.select import NoClearPass
from skywitness.imagery.window import Window
from skywitness.measure.water import GREEN, NIR

LAKE = {"kind": "reservoir", "bbox": [-6.4, 32.0, -6.3, 32.1], "source": "relation/1"}


def claim(start: str, end: str, within: bool = True, kind: str = "water_loss") -> dict[str, Any]:
    return {"type": kind, "start": start, "end": end, "claimed": 40.0, "claimed_unit": "percent",
            "comparison": "about", "dried_up": False, "within": within}  # fmt: skip


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Between May and July 2025, the lake shrank by 40%.", True),
        ("The lake lost 40% of its water from 3 May to 20 July 2025.", True),
        ("Since March 2026, the lake has lost 40% of its surface.", True),
        ("In July 2025 the lake shrank by 40% within three weeks.", True),
        ("The lake lost 40% of its surface in just two months, by July 2025.", True),
        ("The lake had shrunk by 40% in July 2025.", False),
        ("In summer 2025 the lake was 40% smaller.", False),
        ("The lake between Reno and Truckee shrank by 40% in July 2025.", False),
    ],
)
def test_a_claim_about_a_short_time_names_its_length_or_both_ends(
    text: str, expected: bool
) -> None:
    assert names_a_span(text) is expected


def lake(water_pixels: int) -> Window:
    index = np.where(np.arange(100) < water_pixels, 0.5, -0.5).reshape(10, 10)
    bands = {GREEN: 0.1 * (1 + index), NIR: 0.1 * (1 - index)}
    return Window(bands, np.ones((10, 10), bool), np.zeros((10, 10), bool))


def passes(monkeypatch: pytest.MonkeyPatch, before: str, after: str) -> list[Any]:
    """Every search for an image. The first finds `before`, the other one `after`."""
    asked: list[Any] = []

    def search(collection: str, _box: Any, grid: Any, _bands: Any, day: date, step: int) -> Any:
        asked.append((collection, day, step))
        found = before if step == 1 else after
        stamp = found.replace("-", "")
        return [item("x", "31TBF", f"GS2A_{stamp}T104619_0", "05.11")], lake(
            80 if step == 1 else 40
        )

    monkeypatch.setattr(pipeline, "nearest_clear_pass", search)
    return asked


def test_a_short_change_uses_only_images_from_inside_its_period(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    asked = passes(monkeypatch, "2025-05-06", "2025-07-28")
    pipeline.find_images(claim("2025-05-01", "2025-07-31"), LAKE)
    assert [(day, step) for _, day, step in asked] == [
        (date(2025, 5, 1), 1),
        (date(2025, 7, 31), -1),
    ]


def test_a_part_of_the_period_without_images_widens_the_range(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    short = claim("2025-05-01", "2025-07-31")
    passes(monkeypatch, "2025-05-01", "2025-07-31")
    whole = pipeline.measure_change(short, pipeline.find_images(short, LAKE))[0]
    passes(monkeypatch, "2025-05-16", "2025-07-16")
    part = pipeline.measure_change(short, pipeline.find_images(short, LAKE))[0]
    assert (whole["best"], part["best"]) == (50, 50)
    assert whole["high"] == 60
    assert part["high"] == pytest.approx(60 * 91 / 61, abs=0.01)


def test_images_that_miss_most_of_the_period_settle_nothing(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    passes(monkeypatch, "2025-05-28", "2025-07-04")
    with pytest.raises(NoClearPass):
        pipeline.find_images(claim("2025-05-01", "2025-07-31"), LAKE)


def test_a_short_change_never_takes_a_later_image(monkeypatch: pytest.MonkeyPatch) -> None:
    short = claim("2025-05-01", "2025-07-31")
    passes(monkeypatch, "2025-05-01", "2025-07-31")
    unsure = pipeline.measure_change(short, pipeline.find_images(short, LAKE))[0]
    unsure |= {"low": 5.0, "high": 90.0, "water": {"before_ha": 1000}}
    assert not pipeline.may_look_again(short, unsure)
    assert pipeline.may_look_again(short | {"within": False}, unsure)


def landsat(platform: str, day: str, row: str = "031", tier: str = "T1") -> Item:
    when = datetime.fromisoformat(day).replace(tzinfo=UTC)
    properties = {"platform": platform, "landsat:wrs_path": "198", "landsat:wrs_row": row,
                  "landsat:collection_category": tier, "created": "2022"}  # fmt: skip
    return Item(f"{platform}{day}{row}", None, None, when, properties, collection=LANDSAT)


def test_landsat_images_with_stripes_or_a_loose_position_are_left_out() -> None:
    assert usable_landsat(landsat("landsat-5", "2010-07-01"))
    assert usable_landsat(landsat("landsat-7", "2002-07-01"))
    assert not usable_landsat(landsat("landsat-7", "2010-07-01"))
    assert not usable_landsat(landsat("landsat-5", "2010-07-01", tier="T2"))


def test_two_neighbouring_landsat_images_are_one_pass() -> None:
    items = [landsat("landsat-5", "2010-07-01", row) for row in ("031", "032")]
    groups = group_passes([*items, landsat("landsat-5", "2010-07-17")])
    assert [len(group) for group in groups] == [2, 1]


def test_landsat_values_use_their_own_scale() -> None:
    values = to_reflectance(np.array([0, 7273, 18182]), LANDSAT)
    np.testing.assert_allclose(values, [np.nan, 0.0, 0.3], atol=1e-4)


@pytest.mark.parametrize(
    ("kind", "start", "within", "expected"),
    [
        ("wildfire", "2016-08-01", False, LANDSAT),
        ("wildfire", "2017-08-01", False, "sentinel-2-l2a"),
        ("water_loss", "2017-08-01", False, LANDSAT),  # compared with August 2016
        ("water_loss", "2017-08-01", True, "sentinel-2-l2a"),
        ("water_loss", "2018-08-01", False, "sentinel-2-l2a"),
    ],
)
def test_one_satellite_takes_both_images(
    kind: str, start: str, within: bool, expected: str
) -> None:
    assert pipeline.source_for(claim(start, start[:8] + "31", within, kind)) == expected


def test_older_forest_claims_cannot_be_checked() -> None:
    assert first_day("wildfire") == first_day("water_loss") == date(1985, 1, 1)
    assert first_day("forest_loss") == date(2017, 1, 1)


def test_landsat_is_credited() -> None:
    measured = {
        "collection": LANDSAT,
        "before": {"day": "2010-06-20"},
        "after": {"day": "2010-08-07"},
    }
    lines = card.credits(measured, {"source": "user"})
    assert lines == ["Landsat images of 2010 courtesy of the U.S. Geological Survey"]


def test_the_card_says_which_patches_were_counted() -> None:
    claim = {"type": "wildfire"}
    assert "largest burnt patch" in card.what_is_measured(claim, {"others_ha": 0})
    assert "all patches we found" in card.what_is_measured(claim, {"largest_ha": 100})
    assert "border of the region" in card.what_is_measured(claim, {"whole_region": True})


@pytest.mark.parametrize(("details", "expected_m"), [({}, 20.5), ({"whole_region": True}, 100)])
def test_a_region_is_drawn_no_finer_than_it_was_measured(
    details: dict[str, Any], expected_m: float, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("SKYWITNESS_CACHE", str(tmp_path))
    monkeypatch.setattr(website, "make_map", lambda *wanted: {"finest_m": wanted[-1]})
    run = "3f0c1f0e-0000-4000-8000-000000000000"
    webmap.save_mask(np.ones((2, 2), bool), webmap.map_folder(run) / "mask.npz")
    measured = {"resolution_m": 100 if details else 20} | details
    check = {"id": run, "status": "done", "claim": {"type": "wildfire"}, "measurement": measured}
    assert website.drawn_map(check) == {"finest_m": expected_m}
