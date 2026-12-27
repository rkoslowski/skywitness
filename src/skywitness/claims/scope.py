"""Decide whether a claim may be checked at all, before anything is looked up."""

import re
from dataclasses import dataclass
from datetime import date

from skywitness.claims.parse import ParsedClaim

# Sentinel-2 covers the whole world with both satellites from here on. SPEC section 2.
ARCHIVE_START = date(2017, 1, 1)
SUPPORTED_TYPES = ("wildfire", "water_loss", "forest_loss")

# The model's label can miss these, so words decide too. Either one is enough to decline.
_OUT_OF_SCOPE = re.compile(
    r"\b(?:militar(?:y|ily)|army|armies|troops?|soldiers?|battalions?|brigades?|barracks|"
    r"air ?strikes?|missiles?|rockets?|shell(?:ed|ing)|bomb(?:s|ed|ing|ings)?|warships?|warplanes?|"
    r"drone (?:strikes?|attacks?)|attack(?:s|ed)?|artillery|munitions?|ammunition|invasion|"
    r"front ?lines?|refugees?|migrants?|border (?:crossings?|guards?|posts?|patrols?)|"
    r"(?:my|his|her|their) (?:\w+ )?(?:house|home|garden|yard|property)|"
    r"(?:neighbou?r|ex-?(?:wife|husband))(?:'s|s'|s)?|"
    r"private (?:\w+ )?(?:house|home|garden|residence))\b",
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
GERMAN = Stop(
    "declined",
    "language_not_supported",
    "Claims in German are not supported yet. Please write the claim in English.",
)


def check_text(text: str, language: str) -> Stop | None:
    """Checks that need no model."""
    if _OUT_OF_SCOPE.search(text):
        return OUT_OF_SCOPE
    return GERMAN if language == "de" else None


def names_cause(text: str) -> bool:
    return bool(_BLAME.search(text))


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
    if claim.type not in SUPPORTED_TYPES:
        name = claim.type.replace("_", " ")
        return Stop("declined", "type_not_supported", f"Claims about {name} are not supported yet.")
    if not claim.place:
        return Stop("cannot_tell", "place_unclear", "The claim names no place.")
    if claim.start is None:
        return Stop("cannot_tell", "date_unclear", "The claim does not say when it happened.")
    if claim.start < ARCHIVE_START:
        return Stop(
            "cannot_tell", "before_archive", f"Usable images start in {ARCHIVE_START.year}."
        )
    if claim.start > today:
        return Stop("cannot_tell", "no_scenes", "The claimed period is in the future.")
    return None
