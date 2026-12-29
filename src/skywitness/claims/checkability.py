"""Decide whether satellite images could settle a claim, before any image is searched. ADR 0013.

Pure functions. They run after the user confirmed the place. Each check only stops what images can
never settle: when in doubt, the claim goes on, and the measurement decides.

Cloud is left out on purpose. The scene metadata does not tell whether a place was visible, so the
image search finds that out.
"""

import math
import re
from datetime import date
from typing import Any

from skywitness.claims.places import KM_PER_DEGREE
from skywitness.claims.scope import Stop, first_day
from skywitness.imagery.search import Bbox, middle
from skywitness.measure import forest, water
from skywitness.verdict.rules import MIN_CHANGE_HA

Record = dict[str, Any]

LAKE_KINDS = ("water", "reservoir", "natural", "lake")

# Sentinel-2 passes the same place about every 5 days. A shorter state may never be on an image.
MIN_STATE_DAYS = 5
# If the checked area covers less of the named place than this, it is only a part of it.
MIN_COVERED_SHARE = 0.5

_COUNTS = {
    "a": 1, "an": 1, "one": 1, "a single": 1, "two": 2, "a couple of": 2, "three": 3, "a few": 3,
    "four": 4, "five": 5, "several": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
}  # fmt: skip
_DAYS = {"hour": 1 / 24, "day": 1, "night": 1, "weekend": 2, "week": 7, "month": 30, "year": 365}
_COUNT = r"\d+(?:\.\d+)?|" + "|".join(sorted(_COUNTS, key=len, reverse=True))
# "for two days" is how long it lasted. "in two days" is how fast it happened, and may still last.
_LASTED = re.compile(
    r"\b(?:for|last(?:s|ed|ing))\s+(?P<open>(?:more than|at least|over|longer than)\s+)?"
    r"(?:(?:only|just|about|around|almost|nearly|roughly|up to|less than|under|the last|the past)"
    rf"\s+)*(?:(?:{_COUNT})\s*(?:to|or|-)\s*)?(?P<count>{_COUNT})[\s-]+"
    rf"(?P<unit>{'|'.join(_DAYS)})s?\b",
    re.IGNORECASE,
)
_BRIEFLY = re.compile(r"\bbriefly\b", re.IGNORECASE)


def lasted_days(text: str) -> float | None:
    """How long the claimed state lasted, if the text gives a length that it did not exceed."""
    found = list(_LASTED.finditer(text))
    if any(match["open"] for match in found):
        return None
    lengths = []
    for match in found:
        count = match["count"].lower()
        lengths.append(float(_COUNTS.get(count) or count) * _DAYS[match["unit"].lower()])
    if lengths:
        return max(lengths)
    return 1.0 if _BRIEFLY.search(text) else None


def box_ha(bbox: Bbox) -> float:
    west, south, east, north = bbox
    width_km = (east - west) * KM_PER_DEGREE * math.cos(math.radians((south + north) / 2))
    return width_km * (north - south) * KM_PER_DEGREE * 100


def covered_share(checked: Bbox, named: Bbox) -> float:
    """How much of the named box lies inside the checked one."""
    west, south = max(checked[0], named[0]), max(checked[1], named[1])
    east, north = min(checked[2], named[2]), min(checked[3], named[3])
    if east < west or north < south:
        return 0.0
    whole = box_ha(named)
    return min(1.0, box_ha((west, south, east, north)) / whole) if whole else 1.0


def is_only_a_part(checked: Bbox, named: Bbox) -> bool:
    """No overlap at all means that the user replaced a wrong match, so it is not a part."""
    return 0 < covered_share(checked, named) < MIN_COVERED_SHARE


def _largest_change_ha(claim: Record, place: Record) -> float | None:
    """The largest change in hectares that the claim can mean, or None if nothing limits it."""
    if claim["claimed"] is not None and claim["claimed_unit"] == "ha":
        return claim["claimed"]
    # Only the map's outline of a lake limits its size. A box marked by hand can be a point.
    if (
        claim["type"] != "water_loss"
        or place["source"] == "user"
        or place["kind"] not in LAKE_KINDS
    ):
        return None
    share = 1.0 if claim["claimed"] is None else claim["claimed"] / 100
    west, south, east, north = place["bbox"]
    return share * box_ha((west, south, east, north))


def check_claim_and_place(claim: Record, place: Record) -> Stop | None:
    """The gate. None means that the images are worth a look."""
    largest_ha = _largest_change_ha(claim, place)
    if largest_ha is not None and largest_ha < MIN_CHANGE_HA:
        return Stop(
            "cannot_tell",
            "too_small_to_see",
            f"The claimed change is smaller than {MIN_CHANGE_HA:.0f} hectares. That is too small "
            "for these free images, where one pixel covers 20 by 20 metres.",
        )
    if claim["type"] == "wildfire":
        return None  # a burn scar stays visible for months, and needs no image from a year before
    lasted = claim.get("lasted_days") if claim["type"] == "water_loss" else None
    if lasted is not None and lasted < MIN_STATE_DAYS:
        return Stop(
            "cannot_tell",
            "too_brief",
            f"The claimed state lasted less than {MIN_STATE_DAYS} days. The satellites pass about "
            f"every {MIN_STATE_DAYS} days, so there may be no image of it.",
        )
    start, end = date.fromisoformat(claim["start"]), date.fromisoformat(claim["end"])
    if claim["type"] == "water_loss":
        before = start if claim.get("within") else water.comparison_days(start, end)[0]
    else:
        west, south, east, north = place["bbox"]
        where = middle((west, south, east, north))
        before = forest.comparison_days(start, end, where, date.today())[0]
    if before < (archive := first_day(claim["type"])):
        return Stop(
            "cannot_tell",
            "before_archive",
            f"To check this, we would need an image from {before:%B %Y}. Usable images start in "
            f"{archive.year}.",
        )
    return None
