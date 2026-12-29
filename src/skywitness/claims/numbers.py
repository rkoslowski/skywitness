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
    "hat ist war wird wurde wurden sind mehr weniger als über unter".split()
)
_ENGLISH = frozenset(
    "the a of on at by to from near and has have is were since more less than over under between "
    "there it for".split()
)


def detect_language(text: str) -> str:
    """en or de, from the small words that every sentence has."""
    words = re.findall(r"[^\W\d]+", text.lower())
    german, english = (sum(w in known for w in words) for known in (_GERMAN, _ENGLISH))
    return "de" if german > english else "en"


# Tried in this order at the text right after the number.
_UNITS = {
    "ha": r"ha\b|hectares?\b|hektar",
    "km2": r"km2\b|km²|sq\.? ?km\b|square kilomet(?:re|er)s?\b|quadratkilometer",
    "m2": r"m2\b|m²|square met(?:re|er)s?\b|quadratmeter",
    "acre": r"acres?\b",
    "percent": r"%|per ?cent\b|prozent",
}


_SIZE = re.compile(
    r"(?<![\d.,])\d[\d.,]*(?:[ \u00a0\u202f]\d{3}(?!\d))*"
    rf"(?:\s*(?:{'|'.join(_FACTORS)})\b)?[\s-]*(?:{'|'.join(_UNITS.values())})",
    re.IGNORECASE,
)


def _unit_at(text: str) -> str | None:
    for unit, pattern in _UNITS.items():
        if re.match(rf"[\s-]*(?:{pattern})", text, re.IGNORECASE):
            return unit
    return None


def _digits(text: str) -> str:
    return re.sub(r"\D", "", text)


def _value(digits: str, language: str) -> float | None:
    """None if this is no number, such as the date 12.07.2025."""
    digits = re.sub(r"\s", "", digits)
    # 12,5 in an English text can only be a decimal comma: thousands come in threes.
    for decimal, thousands in ((",", "."), (".", ","))[:: 1 if language == "de" else -1]:
        point, group = re.escape(decimal), re.escape(thousands)
        if re.fullmatch(rf"(\d+|\d{{1,3}}({group}\d{{3}})+)({point}\d+)?", digits):
            return float(digits.replace(thousands, "").replace(decimal, "."))
    return None


def _sizes(claim: str, digits: str | None = None) -> set[tuple[float, str | None]]:
    """The value and unit of every number in the claim, or only of those with these digits."""
    sizes = set()
    for match in _NUMBER.finditer(claim):
        if digits is not None and _digits(match[1]) != digits:
            continue
        factor = _FACTORS.get((match[2] or "").lower())
        after = claim[match.end(2 if factor else 1) :]
        value = _value(match[1], detect_language(claim))
        if value is not None:
            sizes.add((value * (factor or 1), _unit_at(after)))
    return sizes


def all_sizes(claim: str) -> set[tuple[float, str]]:
    """Every different number with a unit of area or a percent sign."""
    return {(value, unit) for value, unit in _sizes(claim) if unit}


def size_text(claim: str) -> str | None:
    """The one size as the claim writes it, such as "5,000 hectares", to mark it in the text."""
    found = [size[0] for size in _SIZE.finditer(claim)]
    return found[0] if len(found) == 1 else None


def size_in_claim(answer: str, claim: str) -> tuple[float, str | None]:
    """The value and unit of the number in the claim that `answer` points to.

    A model may drop separators or be wrong, so its answer only selects a number. The value
    always comes from the claim's own text. 1,200 is 1200 in English and 1.2 in German.
    """
    wanted = _digits(answer)
    sizes = _sizes(claim, wanted)
    if not wanted or len(sizes) != 1:
        raise ValueError(f"not one clear number in the claim: {answer!r}")
    return sizes.pop()
