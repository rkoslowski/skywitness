import json
from datetime import date

import pytest

from evals.parsing.run import wrong_fields
from skywitness.claims.parse import read_answer

GOOD = {
    "type": "wildfire",
    "place": "Paüls, Spain",
    "start": "2025-07-01",
    "end": "2025-07-31",
    "value": 2000,
    "unit": "ha",
    "comparison": "about",
}


def test_reads_a_good_answer() -> None:
    claim = read_answer(json.dumps(GOOD))
    assert (claim.start, claim.value) == (date(2025, 7, 1), 2000)


@pytest.mark.parametrize(
    "change",
    [
        {"type": "war"},
        {"type": None},
        {"unit": "miles"},
        {"start": "2025-02-30"},
        {"start": "2025-08-01"},
        {"value": "2000"},
        {"value": True},
        {"verdict": "supported"},
    ],
)
def test_refuses_unusable_answers(change: dict[str, object]) -> None:
    with pytest.raises(ValueError):
        read_answer(json.dumps(GOOD | change))


def test_refuses_text_that_is_not_json() -> None:
    with pytest.raises(ValueError):
        read_answer("The fire burned 2,000 ha.")


def test_scoring_names_the_wrong_fields() -> None:
    claim = read_answer(json.dumps(GOOD))
    assert wrong_fields(GOOD | {"place": "Paüls"}, claim) == []
    assert wrong_fields(GOOD | {"place": "Horta", "value": 5000}, claim) == ["place", "value"]
    assert wrong_fields({"type": "out_of_scope"}, claim) == ["type"]
