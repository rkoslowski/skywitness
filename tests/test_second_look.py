"""An open claim about a fire or a lake gets one newer image. ADR 0019."""

from datetime import date
from typing import Any

import numpy as np
import pytest
from test_search import item

from skywitness import pipeline
from skywitness.card import card
from skywitness.imagery.select import NoClearPass
from skywitness.imagery.window import Window

CLAIM = {
    "type": "wildfire",
    "start": "2025-07-01",
    "end": "2025-07-31",
    "claimed": 540.0,
    "claimed_unit": "ha",
    "comparison": "about",
    "dried_up": False,
}


def found(low: float, best: float, high: float, day: str = "2025-08-01") -> dict[str, Any]:
    scene = {"day": day, "ids": [], "links": [day], "visible_share": 1.0}
    sizes = {"best": best, "low": low, "high": high}
    return sizes | {"visible_share": 1.0, "unit": "ha", "before": scene, "after": scene}


OPEN = found(348, 450, 1200)
SETTLED = found(450, 520, 600, "2025-08-06")


@pytest.mark.parametrize(
    ("second", "used"),
    [
        (SETTLED, True),
        (found(1300, 1400, 1500), False),  # it would contradict, but the two images disagree
        (found(300, 450, 1200), False),  # as open as the first
    ],
)
def test_a_newer_image_counts_only_if_it_agrees_and_settles(second: Any, used: bool) -> None:
    assert pipeline.may_look_again(CLAIM, OPEN)
    chosen = pipeline.choose(CLAIM, OPEN, second)
    assert (chosen["best"] == second["best"] and "first_look" in chosen) if used else chosen is OPEN


def test_only_open_claims_about_fires_and_lakes_get_a_second_look() -> None:
    assert not pipeline.may_look_again(CLAIM, SETTLED)
    assert not pipeline.may_look_again(CLAIM | {"type": "forest_loss"}, OPEN | {"forest_ha": 1.0})


@pytest.mark.parametrize("clear", [True, False])
def test_measure_takes_the_next_clear_image(monkeypatch: pytest.MonkeyPatch, clear: bool) -> None:
    window = Window({}, np.ones((1, 1), bool), np.zeros((1, 1), bool))
    passes = [item(f"d{d}", "31TBF", f"GS2A_202507{d}T104619_0", "05.11") for d in ("01", "11")]
    first = pipeline.Images((0.4, 40.8, 0.5, 40.9), (), passes[:1], window, passes[1:], window)
    days = []

    def newer(*args: Any) -> Any:
        days.append(args[4:])
        if not clear:
            raise NoClearPass(date(2025, 7, 12), date(2025, 8, 11), hidden=True)
        return passes[1:], window

    results = iter([(OPEN, None), (SETTLED, None)])
    monkeypatch.setattr(pipeline, "find_images", lambda *_: first)
    monkeypatch.setattr(pipeline, "nearest_clear_pass", newer)
    monkeypatch.setattr(pipeline, "measure_change", lambda *_: next(results))
    monkeypatch.setattr(pipeline, "save_picture", lambda *_: "x.jpg")
    monkeypatch.setattr(pipeline, "save_mask", lambda *_: None)
    run = "3f0c1f0e-0000-4000-8000-000000000000"
    measured = pipeline.measure(CLAIM, {"bbox": first.bbox}, run)["measurement"]
    assert days == [(date(2025, 7, 12), 1)]
    assert measured["best"] == (520 if clear else 450)
    if clear:
        assert measured["first_look"]["after"]["day"] == "2025-08-01"
        place = {"name": "Paüls", "source": "user"}
        extra = {"bbox": [], "resolution_m": 20, "method": {}, "code_version": "test"}
        check = {"claim": CLAIM, "place": place, "measurement": measured | extra}
        check |= {"verdict": {}, "explanation": {"text": ""}}
        assert card(check)["first_look"]["low"] == 348


def test_other_fires_do_not_keep_a_claim_from_its_second_look() -> None:
    claim = CLAIM | {"claimed": 1000.0}
    several = found(400, 450, 500) | {"others_ha": 400.0, "others_high_ha": 400.0}
    verdict = pipeline.judge(claim, pipeline.add_other_fires(claim, several))["verdict"]
    assert verdict["reason"] == "other_fires_nearby"  # without them, it would be contradicted
    assert pipeline.may_look_again(claim, several)


def test_small_patches_nearby_are_not_blamed_for_an_open_claim() -> None:
    few = pipeline.add_other_fires(CLAIM, OPEN | {"others_ha": 6.0, "others_high_ha": 6.0})
    assert pipeline.judge(CLAIM, few)["verdict"]["reason"] == "uncertain_measurement"
