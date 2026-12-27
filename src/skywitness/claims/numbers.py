"""Find and read numbers as people write them in English and German."""

import re

_FACTORS = {
    "thousand": 1_000,
    "tausend": 1_000,
    "million": 1_000_000,
    "millionen": 1_000_000,
    "mio": 1_000_000,
}
# 1,200.5 or 1.200,5 or 1 200, then perhaps a word such as "million".
_NUMBER = re.compile(
    r"(?<![\d.,])(\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?!\d)|\d+(?:[.,]\d+)*)(?:\s*([^\W\d]+))?"
)
# The commonest small words. "am", "an", "in" and "was" exist in both, so they are left out.
_GERMAN = frozenset(
    "der die das den dem des ein eine einen es im vom von bei bis um und auf aus mit seit nach "
    "hat ist war wird wurde wurden sind mehr weniger als über unter".split()  # noqa: SIM905
)
_ENGLISH = frozenset(
    "the a of on at by to from near and has have is were since more less than over under between "
    "there it for".split()  # noqa: SIM905
)


def detect_language(text: str) -> str:
    """en or de, from the small words that every sentence has."""
    words = re.findall(r"[^\W\d]+", text.lower())
    german, english = (sum(w in known for w in words) for known in (_GERMAN, _ENGLISH))
    return "de" if german > english else "en"


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _value(digits: str, language: str) -> float:
    digits = re.sub(r"\s", "", digits)
    decimal, thousands = (",", ".") if language == "de" else (".", ",")
    # 12,5 in an English text can only be a decimal comma: thousands come in threes.
    if thousands in digits and not re.fullmatch(
        rf"\d{{1,3}}({re.escape(thousands)}\d{{3}})+({re.escape(decimal)}\d+)?", digits
    ):
        decimal, thousands = thousands, decimal
    return float(digits.replace(thousands, "").replace(decimal, "."))


def number_in_claim(answer: str, claim: str) -> float:
    """The value of the number in the claim that `answer` points to.

    A model may drop separators or be wrong, so its answer only selects a number. The value
    always comes from the claim's own text. 1,200 is 1200 in English and 1.2 in German.
    """
    wanted = _digits(answer)
    values = {
        _value(match[1], detect_language(claim)) * _FACTORS.get((match[2] or "").lower(), 1)
        for match in _NUMBER.finditer(claim)
        if _digits(match[1]) == wanted
    }
    if not wanted or len(values) != 1:
        raise ValueError(f"not one clear number in the claim: {answer!r}")
    return values.pop()
