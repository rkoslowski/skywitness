import pytest

from skywitness.claims.numbers import read_number


@pytest.mark.parametrize(
    ("text", "language", "expected"),
    [
        ("2,000", "en", 2000),
        ("2.000", "de", 2000),
        ("2.000", "en", 2),
        ("2,000", "de", 2),
        ("12.5", "en", 12.5),
        ("12,5", "de", 12.5),
        ("12,5", "en", 12.5),
        ("12.5", "de", 12.5),
        ("1,234,567.8", "en", 1234567.8),
        ("1.234.567,8", "de", 1234567.8),
        ("2 000", "de", 2000),
        ("300", "en", 300),
        ("1.2 million", "en", 1_200_000),
        ("1,2 Millionen", "de", 1_200_000),
        ("5 tausend", "de", 5000),
    ],
)
def test_reads_numbers(text: str, language: str, expected: float) -> None:
    assert read_number(text, language) == pytest.approx(expected)


@pytest.mark.parametrize("text", ["", "many", "two thousand", "5 dozen", "2,000 ha", "1.2.3,4,5"])
def test_refuses_what_it_cannot_read(text: str) -> None:
    with pytest.raises(ValueError):
        read_number(text, "en")
