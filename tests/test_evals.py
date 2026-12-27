import json
from datetime import date
from pathlib import Path

import numpy as np
import pytest

from evals import images, pipeline, run
from evals.baselines import vision_question
from evals.claims import make_claims, period, round_area, years_earlier
from evals.events import final_map, split
from skywitness import llm
from skywitness.imagery.picture import to_jpeg
from skywitness.imagery.window import Window

DATA = Path(run.__file__).parent / "data"
EVENT = {
    "code": "EMSR812",
    "place": "Pauls",
    "country": "Spain",
    "start": "2025-07-07",
    "map_day": "2025-07-13",
    "burnt_ha": 2033.9,
    "bbox": [0.36, 40.82, 0.62, 40.95],
    "cell": "0_20",
    "fire_years": [2024, 2025],
}
PAIR = {
    "resolution_m": 30,
    "width_km": 22.6,
    "height_km": 15.7,
    "before": {"day": "2025-06-28", "sha256": "a"},
    "after": {"day": "2025-08-02", "sha256": "b"},
}


def product(kind: str, day: str, burnt: object, status: str = "F") -> dict[str, object]:
    return {
        "type": kind,
        "images": [{"acquisitionTime": f"{day}T10:00:00"}],
        "stats": {"Burnt area": {"None": {"total": burnt}}},
        "version": {"statusCode": status},
    }


def test_the_last_finished_map_is_the_final_one() -> None:
    maps = [
        product("DEL", "2025-08-13", 2307.5),
        product("DEL", "2025-08-16", 3456.6),
        product("DEL", "2025-08-18", 9999.0, status="N"),
    ]
    assert final_map(maps) == (3456.6, "2025-08-16")


def test_an_event_without_a_final_number_is_left_out() -> None:
    # Falling back to the earlier number would use a partial map.
    maps = [product("DEL", "2026-08-13", 2307.5), product("GRA", "2026-08-16", "NA")]
    assert final_map(maps) is None
    assert final_map([]) is None


def test_neighbours_share_a_split_and_the_developed_fire_is_never_test() -> None:
    cells = [{"code": f"E{i}", "cell": f"{i // 2}_0"} for i in range(40)]
    events = [*cells, {"code": "EMSR812", "cell": "7_0"}]
    split(events)
    for first, second in zip(events[:40:2], events[1:40:2], strict=True):
        assert first["split"] == second["split"]
    assert events[-1]["split"] == events[14]["split"] == "dev"
    assert {e["split"] for e in events} == {"dev", "test"}


def test_claims_stay_out_of_the_undecided_bands() -> None:
    claims = {c["variant"]: c for c in make_claims(EVENT)}
    ratios = {name: c["claimed_ha"] / EVENT["burnt_ha"] for name, c in claims.items()}
    assert 0.9 < ratios["true"] < 1.1
    assert ratios["inflated"] > 1.8
    assert ratios["reduced"] < 0.45
    assert [c["verdict"] for c in claims.values()] == ["supported"] + ["contradicted"] * 3


def test_shifted_date_skips_years_with_another_fire() -> None:
    shifted = next(c for c in make_claims(EVENT) if c["variant"] == "wrong_date")
    assert (shifted["start"], shifted["end"]) == ("2023-07-01", "2023-07-31")
    assert "July 2023" in shifted["text"]
    every_year = EVENT | {"fire_years": [2022, 2023, 2024]}
    assert "wrong_date" not in {c["variant"] for c in make_claims(every_year)}


def test_periods_and_rounding() -> None:
    assert period(date(2024, 2, 3), date(2024, 2, 9))[1] == date(2024, 2, 29)
    crossing = period(date(2024, 8, 22), date(2024, 9, 4))
    assert crossing == (
        date(2024, 8, 22),
        date(2024, 9, 4),
        "between 22 August and 4 September 2024",
    )
    assert years_earlier(date(2024, 2, 29), 1) == date(2023, 2, 28)
    assert [round_area(a) for a in (2033.9, 103.3, 10413.8, 996.0)] == [2000, 100, 10000, 1000]


def test_committed_claims_match_the_generator() -> None:
    events = json.loads((DATA / "fires.json").read_text())
    made = [c for e in events if e["split"] == "dev" for c in make_claims(e)]
    assert made == json.loads((DATA / "claims_dev.json").read_text())


def test_fingerprint_follows_the_claim_and_the_images() -> None:
    claim = make_claims(EVENT)[0]
    base = run.fingerprint("vision", claim, PAIR)
    assert base == run.fingerprint("vision", claim, PAIR)
    assert base != run.fingerprint("vision", claim | {"text": "Other"}, PAIR)
    assert base != run.fingerprint("vision", claim, PAIR | {"after": {"day": "x", "sha256": "c"}})
    assert run.fingerprint("vision", claim, PAIR | {"after": None}) is None
    assert run.fingerprint("memory", claim, PAIR) == run.fingerprint(
        "memory", claim, PAIR | {"after": None}
    )


def test_the_question_gives_the_size_of_the_image() -> None:
    assert "22.6 by 15.7 km, which is 35,482 hectares" in vision_question(
        make_claims(EVENT)[0], PAIR
    )


def test_a_worse_score_is_noticed() -> None:
    expected = {"vision": {"macro_f1": 0.5, "wrong_confident": 0.2}}
    assert not run.got_worse({"vision": {"macro_f1": 0.5, "wrong_confident": 0.1}}, expected)
    assert run.got_worse({"vision": {"macro_f1": 0.4, "wrong_confident": 0.2}}, expected)
    assert run.got_worse({"vision": {"macro_f1": 0.5, "wrong_confident": 0.3}}, expected)


@pytest.mark.parametrize("answer", ["", '{"reason": "cut off', "{}"])
def test_a_broken_answer_counts_as_cannot_tell(answer: str) -> None:
    assert run.read_verdict(answer) == "cannot_tell"


def test_images_are_jpeg_and_missing_pixels_are_black() -> None:
    band = np.full((64, 64), np.nan, dtype="float32")
    bands = ("swir22", "nir08", "red")
    window = Window(dict.fromkeys(bands, band), band > 0, band > 0)
    assert to_jpeg(window, bands).startswith(b"\xff\xd8")


def test_the_recordings_hold_only_development_events() -> None:
    for kind, (file, name) in images.EVENTS.items():
        test = {e[name] for e in json.loads((DATA / file).read_text()) if e["split"] != "dev"}
        claims, pairs = run.load(kind)
        assert test and not test & {c["event"] for c in claims}
        assert not any(key.startswith(f"{event}_") for key in pairs for event in test)
        assert not test & set(pipeline.confirmed_places(kind))


def test_water_claims_get_their_own_prompt() -> None:
    fire, lake = run.load("wildfire")[0][0], run.load("water_loss")[0][0]
    assert "wildfire" in json.dumps(run.request_for("memory", fire, {}, []))
    assert "wildfire" not in json.dumps(run.request_for("memory", lake, {}, []))


def test_a_pipeline_answer_must_be_recorded(monkeypatch: pytest.MonkeyPatch) -> None:
    before = llm.ask
    with pipeline.recorded_model() as model:
        with pytest.raises(SystemExit, match="No recorded pipeline answer"):
            llm.ask("a prompt that nobody recorded", "", {})
        assert model.used == {}
    assert llm.ask is before
