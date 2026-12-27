from datetime import date

import pytest

from skywitness.claims.numbers import detect_language
from skywitness.claims.parse import ParsedClaim
from skywitness.claims.scope import GERMAN, OUT_OF_SCOPE, check_claim, check_text

TODAY = date(2026, 12, 27)


def claim(**changes: object) -> ParsedClaim:
    fields: dict[str, object] = {
        "language": "en",
        "type": "wildfire",
        "place": "Paüls, Spain",
        "start": date(2025, 7, 1),
        "end": date(2025, 7, 31),
        "value": 2000.0,
        "unit": "ha",
        "comparison": "about",
    }
    return ParsedClaim(**(fields | changes))  # type: ignore[arg-type]


@pytest.mark.parametrize(
    "text",
    [
        "A missile started a fire of 200 hectares near Kharkiv.",
        "Troops burned fields near the village in May 2024.",
        "The air strike set 50 ha of forest on fire.",
        "The garden of my neighbour burned down in July 2024.",
        "Trees around her private home were cleared in 2023.",
        "Soldiers have cleared forest at the border crossing.",
    ],
)
def test_words_alone_can_decline(text: str) -> None:
    assert check_text(text, "en") is OUT_OF_SCOPE


@pytest.mark.parametrize(
    "text",
    [
        "The fire near Paüls burned 5,000 hectares in July 2025.",
        "Lake Sawa dried up in 2022.",
        "A wildfire destroyed 300 hectares around Fort Collins, close to homes.",
        "The reservoir near the border between Spain and Portugal lost half its water.",
    ],
)
def test_ordinary_claims_pass(text: str) -> None:
    assert check_text(text, detect_language(text)) is None


def test_german_gets_its_own_message() -> None:
    text = "Der Brand bei Jüterbog hat im Juni 2023 mehr als 700 Hektar zerstört."
    stop = check_text(text, detect_language(text))
    assert stop is GERMAN
    assert "German" in GERMAN.message and "English" in GERMAN.message
    # Out of scope wins, so that rewriting in English is not suggested.
    assert check_text("Der Brand kam von einer missile.", "de") is OUT_OF_SCOPE


@pytest.mark.parametrize(
    ("changes", "reason"),
    [
        ({"type": "out_of_scope"}, "out_of_scope"),
        ({"type": "other"}, "not_physical"),
        ({"type": "flood"}, "type_not_supported"),
        ({"place": None}, "place_unclear"),
        ({"start": None, "end": None}, "date_unclear"),
        ({"start": date(2016, 12, 31)}, "before_archive"),
        ({"start": date(2027, 1, 1), "end": None}, "no_scenes"),
    ],
)
def test_reasons_to_stop(changes: dict[str, object], reason: str) -> None:
    stop = check_claim(claim(**changes), TODAY)
    assert stop is not None and stop.reason == reason


def test_a_usable_claim_goes_on() -> None:
    assert check_claim(claim(), TODAY) is None
    assert check_claim(claim(type="water_loss", start=date(2017, 1, 1)), TODAY) is None
