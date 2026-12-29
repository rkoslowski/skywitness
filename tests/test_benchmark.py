"""The file that others download."""

import json

import pytest

from evals import benchmark

ROWS = benchmark.rows()


def test_the_published_file_is_up_to_date() -> None:
    assert benchmark.OUTPUT.read_text() == benchmark.as_lines(ROWS)


def test_every_claim_has_an_id_and_a_label() -> None:
    assert len({row["id"] for row in ROWS}) == len(ROWS)
    assert all(row["text"] and row["label"] in benchmark.VERDICTS for row in ROWS)


def test_no_box_from_openstreetmap_is_published() -> None:
    boxed = [row for row in ROWS if "bbox" in row]
    assert boxed and all(row["type"] == "wildfire" for row in boxed)
    assert '"place"' not in json.dumps(ROWS)


def test_answers_are_scored() -> None:
    right = benchmark.score(ROWS, {row["id"]: row["label"] for row in ROWS})
    assert all(benchmark.METRICS["right"](part) == 1 for part in right.values())
    silent = benchmark.score(ROWS, {})["development, generated wildfire"]
    assert all(one.got == "cannot_tell" for one in silent)
    with pytest.raises(ValueError, match="no such claim"):
        benchmark.score(ROWS, {"other": "supported"})
