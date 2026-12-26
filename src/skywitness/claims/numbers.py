"""Read numbers as people write them in English and German."""

import re

_FACTORS = {
    "thousand": 1_000,
    "tausend": 1_000,
    "million": 1_000_000,
    "millionen": 1_000_000,
    "mio.": 1_000_000,
}
_NUMBER = re.compile(r"([0-9][0-9.,\s]*?)\s*([a-z]+\.?)?", re.IGNORECASE)


def read_number(text: str, language: str) -> float:
    """1,200 is 1200 in English and 1.2 in German. Raises ValueError if unclear."""
    match = _NUMBER.fullmatch(text.strip())
    if not match:
        raise ValueError(f"not a number: {text!r}")
    digits, word = re.sub(r"\s", "", match[1]), (match[2] or "").lower()
    if word and word not in _FACTORS:
        raise ValueError(f"unknown word after the number: {text!r}")
    decimal, thousands = (",", ".") if language == "de" else (".", ",")
    # 12,5 in an English text can only be a decimal comma: thousands come in threes.
    if thousands in digits and not re.fullmatch(
        rf"\d{{1,3}}({re.escape(thousands)}\d{{3}})+({re.escape(decimal)}\d+)?", digits
    ):
        decimal, thousands = thousands, decimal
    plain = digits.replace(thousands, "").replace(decimal, ".")
    return float(plain) * _FACTORS.get(word, 1)
