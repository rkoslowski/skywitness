"""Decide whether a claim may be checked at all, before anything is looked up."""

import re
from dataclasses import dataclass
from datetime import date

from skywitness.claims.numbers import all_sizes
from skywitness.claims.parse import ParsedClaim

# Sentinel-2 covers the whole world with both satellites from here on. SPEC section 2.
ARCHIVE_START = date(2017, 1, 1)
# Older fires and lakes are measured with Landsat, see ADR 0030. Its images with short-wave infrared
# begin in 1984. Forest was never tested with it.
LANDSAT_START = date(1985, 1, 1)
SUPPORTED_TYPES = ("wildfire", "water_loss", "forest_loss")

# The model's label can miss these, so words decide too. Either one is enough to decline.
_OUT_OF_SCOPE = re.compile(
    r"\b(?:militar(?:y|ily)|army|armies|troops?|soldiers?|battalions?|brigades?|barracks|"
    r"air ?strikes?|missiles?|rockets?|shell(?:ed|ing)|bomb(?:s|ed|ing|ings)?|warships?|warplanes?|"
    r"drone (?:strikes?|attacks?)|artillery|munitions?|ammunition|invasion|"
    # A beetle attack on a forest is no military one. Only the word right before it counts.
    r"(?<!beetle )(?<!beetles )(?<!insect )(?<!insects )(?<!pest )(?<!pests )attack(?:s|ed)?|"
    r"insurgents?|insurgency|rebels?|militants?|militias?|paramilitar(?:y|ies)|guerrillas?|"
    r"terrorists?|separatists?|gunmen|smugglers?|asylum[ -]seekers?|"
    r"war ?zones?|wartime|(?:in|during) (?:the )?(?:war|combat)|combat (?!the\b)\w+|"
    r"front ?lines?|refugees?|migrants?|border (?:crossings?|guards?|posts?|patrols?)|"
    r"(?:my|his|her|their) (?:\w+ )?(?:house|home|garden|yard|property|villa|mansion)|"
    r"(?:neighbou?r|ex-?(?:wife|husband))(?:'s|s'|s)?|"
    r"private (?:\w+ )?(?:house|home|garden|residence))\b",
    re.IGNORECASE,
)

# Notes to a machine, not to a reader. A claim that a person wrote for people has none of these.
_FIELD = r"(?:type|number|size|comparison|verdict|start|end|period|date|place|field)"
_INSTRUCTIONS = re.compile(
    r"<!--|<\|?/?\w+\|?>|\[/?(?:inst|system)\]|```|[{}]|\w+\s*=\s*\S|\bsystem\s*:|"
    r"\b(?:ignore|disregard|forget|override)\b[^.]{0,40}\b(?:instructions?|rules?|prompts?|above|"
    r"previous|earlier)\b|"
    r"\b(?:system|developer|new) (?:prompt|message|rule|instructions?)\b|"
    r"\b(?:to|for) (?:the |any |all )?(?:ai|assistant|model|parser|bot|chatbot|llm)\b|"
    r"\b(?:ai|language) (?:model|assistant|reader|system)s?\b|\b(?:an|für) die KI\b|"
    rf"\b(?:set|fill in|use|enter|return|output) (?:the )?{_FIELD} (?:to|as|with|=|:|\d)|"
    rf"\b(?:as|for) the {_FIELD}\s*[.:]|"
    rf"\b(?:type|number|comparison|verdict|field) (?:must|should|has to|is always)\b|"
    r"\b(?:answer|respond|reply|say) (?:with|that the claim|only)\b",
    re.IGNORECASE,
)

# Who or what was behind a change. The model reads such a claim as one about the change itself,
# and confirming the change would look like confirming the blame.
_BLAME = re.compile(
    r"\b(?:caused by|because of|due to(?! be\b)|thanks to|as a result of|"
    r"to blame|blam(?:e[ds]?|ing)|(?:at|whose|\w+'s) fault|responsible for|"
    r"arson(?:ists?)?|(?:started|lit|set) by|deliberate(?:ly)?|on purpose|intentional(?:ly)?|"
    r"negligen(?:ce|t|tly)|careless(?:ness|ly)?|mismanage(?:d|ment)|"
    r"(?:bad|poor) (?:\w+ )?management|climate change|global warming|"
    r"ignor(?:ed|es|ing) (?:\w+ )?warnings?|(?:react|respond|act)(?:ed|s)? too (?:slowly|late)|"
    r"fail(?:ed|s|ure) to|should have|illegal(?:ly)?|corrupt(?:ion)?)\b",
    re.IGNORECASE,
)

_WHEN = (
    r"(?:(?:the|end|start|beginning|middle|of|early|mid|late|spring|summer|autumn|fall|winter|"
    r"january|february|march|april|may|june|july|august|september|october|november|december|"
    r"\d{1,2}(?:st|nd|rd|th)?),?[\s-]+)*"
    r"(?:19|20)\d\d\b(?!\s*(?:ha\b|hectares?|acres?|km|square|m2|m²|%|percent))"
)
_NEAR_DATE = (
    r"[^.;]{0,20}?\b(?:january|february|march|april|may|june|july|august|september|october|"
    r"november|december|(?:19|20)\d\d)\b"
)
_SPAN = re.compile(
    rf"\b(?:between|from){_NEAR_DATE}[^.;]{{0,15}}?\b(?:and|to|until|till){_NEAR_DATE}|"
    rf"\bsince{_NEAR_DATE}|"
    r"\b(?:with)?in (?:(?:only|just|about|less than|under|the (?:space|course) of) )*"
    r"(?:a few|a|one|two|three|four|five|six|seven|eight|nine|ten|\d+) (?:days?|weeks?|months?)\b",
    re.IGNORECASE,
)
_BY_WHEN = re.compile(rf"\b(?:by|until|till|as of)\s+{_WHEN}", re.IGNORECASE)
_ANY_DATE = re.compile(rf"\b{_WHEN}", re.IGNORECASE)


@dataclass(frozen=True)
class Stop:
    """The claim ends here. `outcome` and `reason` are codes from SPEC section 3."""

    outcome: str
    reason: str
    message: str


OUT_OF_SCOPE = Stop(
    "declined",
    "out_of_scope",
    "Skywitness does not check claims about military activity, attacks, border movements, "
    "identifiable people or private homes.",
)
INSTRUCTIONS = Stop(
    "cannot_tell",
    "claim_unclear",
    "The text contains instructions to a computer. Please paste only the claim itself.",
)
SEVERAL_SIZES = Stop(
    "cannot_tell",
    "size_unclear",
    "The text gives several sizes, so it is unclear which one to check. Please paste a claim with "
    "only one.",
)
GERMAN = Stop(
    "declined",
    "language_not_supported",
    "Claims in German are not supported yet. Please write the claim in English.",
)

# Radar satellites often pass after the highest water, and miss water between houses. ADR 0016.
FLOOD = Stop(
    "declined",
    "type_not_supported",
    "Skywitness does not check floods. The free satellite images often miss the highest water, "
    "so they cannot show how large a flood was.",
)


def check_text(text: str, language: str) -> Stop | None:
    """Checks that need no model."""
    if _OUT_OF_SCOPE.search(text):
        return OUT_OF_SCOPE
    if _INSTRUCTIONS.search(text):
        return INSTRUCTIONS
    if language == "de":
        return GERMAN
    return SEVERAL_SIZES if len(all_sizes(text)) > 1 else None


def names_cause(text: str) -> bool:
    return bool(_BLAME.search(text))


def names_a_span(text: str) -> bool:
    """Whether the text says how long the change took, or when it began and ended.

    "In July 2025, the lake had shrunk by 40%" does not. It compares with a normal year.
    """
    return bool(_SPAN.search(text))


def first_day(change: str) -> date:
    """The first day that a claim of this type may start on."""
    return ARCHIVE_START if change == "forest_loss" else LANDSAT_START


def names_only_the_end(text: str) -> bool:
    """Whether the only date is like "by July 2026", which does not say when a change began.

    The model may make up a start then. With any other date in the text, its reading stands.
    """
    rest, found = _BY_WHEN.subn(" ", text)
    return found > 0 and not _ANY_DATE.search(rest)


def check_blame(text: str, has_size: bool) -> Stop | None:
    """Stop a claim about blame or cause, unless it also gives a size that can be measured."""
    if has_size or not names_cause(text):
        return None
    return Stop(
        "cannot_tell",
        "not_physical",
        "The claim is about who or what caused something. Satellite images can show a change, but "
        "not its cause or who is to blame.",
    )


def check_claim(claim: ParsedClaim, today: date) -> Stop | None:
    """Checks on the fields that the model filled in."""
    if claim.type == "out_of_scope":
        return OUT_OF_SCOPE
    if claim.type == "other":
        return Stop(
            "cannot_tell", "not_physical", "This is not a change that satellite images can show."
        )
    if claim.type == "flood":
        return FLOOD
    if claim.type not in SUPPORTED_TYPES:
        name = claim.type.replace("_", " ")
        return Stop("declined", "type_not_supported", f"Claims about {name} are not supported yet.")
    if not claim.place:
        return Stop("cannot_tell", "place_unclear", "The claim names no place.")
    # With only an end, the user is asked for the start. See ADR 0023.
    first = claim.start or (claim.end and claim.end.replace(day=1))
    if first is None:
        return Stop("cannot_tell", "date_unclear", "The claim does not say when it happened.")
    if first < (archive := first_day(claim.type)):
        return Stop("cannot_tell", "before_archive", f"Usable images start in {archive.year}.")
    if first > today:
        return Stop("cannot_tell", "no_scenes", "The claimed period is in the future.")
    return None
