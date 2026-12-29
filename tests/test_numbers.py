import json
from pathlib import Path

import pytest

from skywitness.claims.numbers import all_sizes, detect_language, size_in_claim, size_text


@pytest.mark.parametrize(
    ("answer", "claim", "expected"),
    [
        ("2,000", "The fire burned 2,000 hectares.", 2000),
        ("2000", "The fire burned 2,000 hectares in July 2025.", 2000),
        ("2.000", "Das Feuer hat im Juli 2025 2.000 Hektar verbrannt.", 2000),
        ("2.5", "Der See ist um 2,5 Quadratkilometer geschrumpft.", 2.5),
        ("2,5", "The lake shrank by 2,5 km2.", 2.5),
        ("1.200", "The lake shrank by 1.200 km2.", 1.2),
        ("1,234,567.8", "The fires burned 1,234,567.8 hectares.", 1234567.8),
        ("12 000", "The fires burned 12 000 hectares.", 12000),
        ("400", "In 2018 400 hectares were lost in the fire.", 400),
        ("1.2", "The fires burned 1.2 million acres.", 1_200_000),
        ("1,2 Millionen", "Die Feuer haben 1,2 Millionen Hektar verbrannt.", 1_200_000),
    ],
)
def test_uses_the_number_in_the_claim(answer: str, claim: str, expected: float) -> None:
    assert size_in_claim(answer, claim)[0] == pytest.approx(expected)


@pytest.mark.parametrize(
    ("claim", "unit"),
    [
        ("It burned 5 hectares.", "ha"),
        ("It burned 5 ha.", "ha"),
        ("It burned 5 km² of land.", "km2"),
        ("It burned 5 square kilometers.", "km2"),
        ("It burned 5 million acres.", "acre"),
        ("A 5-hectare fire.", "ha"),
        ("It lost 5% of its water.", "percent"),
        ("It lost 5 percent.", "percent"),
        ("It covered 5 square metres.", "m2"),
        ("It opened with 5 panels.", None),
        ("It has 5 hats.", None),
    ],
)
def test_reads_the_unit_after_the_number(claim: str, unit: str | None) -> None:
    assert size_in_claim("5", claim)[1] == unit


@pytest.mark.parametrize(
    ("claim", "sizes"),
    [
        ("The fire near Paüls on 12.07.2025 burned 3,000 hectares.", {(3000, "ha")}),
        ("Das Feuer bei Paüls hat am 2.5.2025 rund 300 Hektar verbrannt.", {(300, "ha")}),
        ("A fire burned 1.200.000 hectares in Spain in 2025.", {(1_200_000, "ha")}),
    ],
)
def test_a_date_with_points_is_not_a_size(claim: str, sizes: set[tuple[float, str]]) -> None:
    assert all_sizes(claim) == sizes


def test_refuses_a_number_that_appears_twice_with_different_units() -> None:
    with pytest.raises(ValueError):
        size_in_claim("5", "It burned 5 hectares and 5 acres.")


@pytest.mark.parametrize("answer", ["420.0", "0", "9999", "all", ""])
def test_refuses_fragments_and_inventions(answer: str) -> None:
    with pytest.raises(ValueError):
        size_in_claim(answer, "Das Feuer hat 2020 420.000 Hektar verbrannt.")


@pytest.mark.parametrize("name", ["claims_round1.json", "claims_round2.json"])
def test_language_of_the_eval_claims(name: str) -> None:
    folder = Path(__file__).parent.parent / "evals" / "parsing"
    for claim in json.loads((folder / name).read_text()):
        assert detect_language(claim["en"]) == "en", claim["en"]
        assert detect_language(claim["de"]) == "de", claim["de"]


@pytest.mark.parametrize(
    ("claim", "marked"),
    [
        ("The fire near Paüls burned 5,000 hectares in July 2025.", "5,000 hectares"),
        ("The lake lost 40% of its water.", "40%"),
        ("About 1.2 million acres burned in 2024.", "1.2 million acres"),
        ("Some 30 000 ha of forest are gone.", "30 000 ha"),
        ("The lake dried up in 2024.", None),
        ("The fire burned 20 ha or 30 ha.", None),
    ],
)
def test_the_size_is_marked_as_the_claim_writes_it(claim: str, marked: str | None) -> None:
    assert size_text(claim) == marked
