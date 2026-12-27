import json

import pytest

from evals.claims import DATA, make_water_claims
from evals.reservoirs import largest_loss, pixel_ha, stable_pair, tile_name

LAKE = {
    "name": "Lake Test",
    "country": "Spain",
    "before": "2022-06",
    "after": "2024-06",
    "loss_ha": 1624.5,
    "loss_percent": 68.9,
    "stable": ["2022-07", "2023-07"],
}


def test_tiles_are_named_after_their_upper_left_corner() -> None:
    assert tile_name(2.4, 41.9) == "0E_50N"
    assert tile_name(-7.6, 32.5) == "10W_40N"
    assert tile_name(18.9, -32.2) == "10E_30S"


def test_pixels_shrink_away_from_the_equator() -> None:
    assert pixel_ha(0, 0.00025) == pytest.approx(0.0774, abs=1e-4)
    assert pixel_ha(60, 0.00025) == pytest.approx(0.0387, abs=1e-4)


def test_only_the_same_month_is_compared() -> None:
    # June to December loses more, but that is the season and not a drought.
    months = {"2022_06": (1000.0, 1.0), "2022_12": (300.0, 1.0), "2023_06": (600.0, 1.0)}
    loss = largest_loss(months)
    assert loss and (loss["before"], loss["after"], loss["loss_percent"]) == (
        "2022-06",
        "2023-06",
        40,
    )


def test_badly_seen_months_and_small_losses_do_not_count() -> None:
    assert largest_loss({"2022_06": (1000.0, 1.0), "2023_06": (100.0, 0.9)}) is None
    assert largest_loss({"2022_06": (1000.0, 1.0), "2023_06": (800.0, 1.0)}) is None
    assert largest_loss({}) is None


def test_a_stable_pair_did_not_lose_water() -> None:
    months = {"2022_06": (1000.0, 1.0), "2023_06": (600.0, 1.0), "2024_06": (590.0, 1.0)}
    assert stable_pair(months) == ["2023-06", "2024-06"]
    assert stable_pair({"2022_06": (1000.0, 1.0), "2023_06": (600.0, 1.0)}) is None


def test_water_claims_have_possible_numbers() -> None:
    claims = {c["variant"]: c for c in make_water_claims(LAKE)}
    assert claims["true"]["unit"] == "ha"  # three times 69% is impossible
    assert claims["true"]["claimed"] == 1600
    assert claims["inflated"]["claimed"] > 1.8 * 1624.5
    assert (claims["wrong_date"]["start"], claims["wrong_date"]["end"]) == (
        "2022-07-01",
        "2023-07-31",
    )
    small = {c["variant"]: c for c in make_water_claims(LAKE | {"loss_percent": 28.0})}
    assert small["true"]["unit"] == "percent" and "28%" in small["true"]["text"]
    assert small["inflated"]["claimed"] <= 95


def test_committed_water_claims_match_the_generator() -> None:
    lakes = json.loads((DATA / "reservoirs.json").read_text())
    made = [c for lake in lakes if lake["split"] == "dev" for c in make_water_claims(lake)]
    assert made == json.loads((DATA / "claims_water_dev.json").read_text())
