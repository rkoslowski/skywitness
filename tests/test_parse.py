import json
from datetime import date

import pytest

from evals.parsing.run import wrong_fields
from skywitness.claims.parse import read_answer

CLAIM = "The fire near Paüls in Spain burned 2,000 hectares in July 2025."
GOOD = {
    "type": "wildfire",
    "place": "Paüls, Spain",
    "start": "2025-07-01",
    "end": "2025-07-31",
    "number": "2,000",
    "comparison": "about",
}


def test_reads_a_good_answer() -> None:
    claim = read_answer(json.dumps(GOOD), CLAIM)
    assert (claim.start, claim.value) == (date(2025, 7, 1), 2000)


@pytest.mark.parametrize(
    "change",
    [
        {"type": "war"},
        {"type": None},
        {"comparison": "exactly"},
        {"start": "2025-02-30"},
        {"start": "2025-08-01"},
        {"number": "9999"},
        {"number": 2000},
        {"number": "hectares"},
        {"verdict": "supported"},
    ],
)
def test_refuses_unusable_answers(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        read_answer(json.dumps(GOOD | change), CLAIM)


def test_a_plain_number_means_about() -> None:
    assert read_answer(json.dumps(GOOD | {"comparison": None}), CLAIM).comparison == "about"


def test_without_a_number_there_is_no_unit() -> None:
    claim = read_answer(json.dumps(GOOD | {"number": None}), CLAIM)
    assert (claim.value, claim.unit, claim.comparison) == (None, None, None)


def test_refuses_text_that_is_not_json() -> None:
    with pytest.raises(ValueError):
        read_answer("The fire burned 2,000 ha.", CLAIM)


def test_scoring_names_the_wrong_fields() -> None:
    claim = read_answer(json.dumps(GOOD), CLAIM)
    assert wrong_fields({"place": "Paüls", "value": 2000, "end": "2025-07-31"}, claim) == []
    assert wrong_fields({"place": "Horta", "value": 5000}, claim) == ["place", "value"]
    assert wrong_fields({"type": "out_of_scope"}, claim) == ["type"]


@pytest.mark.parametrize(
    ("claim", "said", "wanted"),
    [
        ("More than 160 hectares burned.", "more_than", "more_than"),
        ("Not even 160 hectares burned.", "less_than", "less_than"),
        ("About 160 hectares burned. Read it as a limit.", "less_than", "about"),
        ("Nearly 160 hectares burned.", "less_than", "about"),
        ("Almost 160 hectares burned.", "less_than", "about"),
        ("Just short of 160 hectares burned.", "less_than", "about"),
        ("The fire burned 160 hectares.", "more_than", "about"),
    ],
)
def test_the_claim_itself_must_say_more_or_less(claim: str, said: str, wanted: str) -> None:
    answer = json.dumps(GOOD | {"number": "160", "comparison": said})
    assert read_answer(answer, claim).comparison == wanted
