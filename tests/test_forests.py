import numpy as np

from evals.claims import make_forest_claims
from evals.forests import loss_by_year, pixel_ha

PLACE = {
    "name": "Testtown",
    "country": "Sweden",
    "loss_ha": {str(year): 100.0 for year in range(2017, 2026)},
}


def test_only_loss_in_forest_counts_and_only_in_its_year() -> None:
    cover = np.array([80, 80, 10, 80])
    loss = np.array([22, 22, 22, 0])
    found = loss_by_year(cover, loss, 0)
    assert found["2022"] == round(2 * pixel_ha(0), 1)
    assert found["2021"] == 0


def test_each_claim_has_the_verdict_that_images_can_give() -> None:
    claims = {c["variant"]: c for c in make_forest_claims(PLACE)}
    assert {name: c["verdict"] for name, c in claims.items()} == {
        "true": "supported",
        "inflated": "contradicted",
        "reduced": "cannot_tell",
        "one_year": "supported",
    }
    assert claims["true"]["claimed_ha"] == 400
    assert claims["one_year"]["claimed_ha"] == 100
    assert claims["true"]["end"][:4] > claims["true"]["start"][:4]


def test_a_wrong_year_is_only_used_if_far_less_was_lost_around_it() -> None:
    quiet = PLACE["loss_ha"] | {"2023": 5.0, "2024": 5.0, "2025": 5.0}
    claims = {c["variant"]: c for c in make_forest_claims(PLACE | {"loss_ha": quiet})}
    assert claims["wrong_date"]["start"] == "2024-01-01"
    assert claims["wrong_date"]["claimed_ha"] >= 200


def test_places_without_real_loss_get_no_claims() -> None:
    empty = {year: 1.0 for year in PLACE["loss_ha"]}
    assert make_forest_claims(PLACE | {"loss_ha": empty}) == []
