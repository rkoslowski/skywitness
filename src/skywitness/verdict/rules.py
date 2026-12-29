"""Decide a verdict from the claimed and the measured size. SPEC section 6. Pure functions."""

import math
from dataclasses import dataclass

from skywitness.imagery.window import MIN_VISIBLE_SHARE

# ratio = claimed / measured. Between these limits the answer is `cannot_tell`.
SUPPORTED_FROM, SUPPORTED_TO = 0.75, 1.25
UNDERSTATED_BELOW, EXAGGERATED_ABOVE = 0.5, 1.5

# Smallest change that 20 m images can show. Starting value from SPEC section 5.
MIN_CHANGE_HA = 5.0

# In a large forest, haze and small shifts add up. A loss must be more than this share of it.
MIN_FOREST_SHARE = 0.002

NEARLY_ALL_VISIBLE = 0.95


@dataclass(frozen=True)
class Measured:
    """The estimate with its bounds, in the unit of the claim.

    `cut_off` means that an unknown part lies outside the images.
    """

    best: float
    low: float
    high: float
    visible_share: float
    cut_off: bool = False


@dataclass(frozen=True)
class Verdict:
    outcome: str
    reason: str
    confidence: str | None = None  # only for `supported` and `contradicted`


def only_what_was_checked(verdict: Verdict, has_size: bool, names_cause: bool) -> Verdict:
    """Support for a part of a claim is not support for the claim. ADR 0014.

    Without a size, only a change was confirmed, and the claim may be about something else. A cause
    is never checked. If the checked part is wrong or unclear, that holds for the whole claim.
    """
    if verdict.outcome != "supported":
        return verdict
    if not has_size:
        return Verdict("partly_checked", "change_found")
    return Verdict("partly_checked", "cause_not_checked") if names_cause else verdict


def loss_without_size(verdict: Verdict, low: float, smallest: float) -> Verdict:
    """For forest, the loss is often clear and only its size is not. ADR 0015."""
    if verdict.reason not in ("uncertain_measurement", "more_than_claimed") or low < smallest:
        return verdict
    reason = "size_not_confirmed" if verdict.reason == "uncertain_measurement" else verdict.reason
    return Verdict("partly_checked", reason)


def ranges_agree(first: Measured, second: Measured) -> bool:
    return first.low <= second.high and second.low <= first.high


def maybe_one_of_many(verdict: Verdict) -> Verdict:
    """For forest, a claim that is too small may mean one clearing of several. ADR 0015."""
    if verdict.reason != "understated":
        return verdict
    return Verdict("cannot_tell", "more_than_claimed")


def refuted_by_map(verdict: Verdict, claimed: float | None, forest_ha: float) -> Verdict:
    """The forest map is from the year 2000 and misses newer forest. ADR 0022.

    If the claim is about more forest than the map shows, a missing loss proves nothing.
    """
    if verdict.outcome != "contradicted" or claimed is None or claimed <= forest_ha:
        return verdict
    return Verdict("cannot_tell", "more_than_forest_map")


def maybe_several_fires(verdict: Verdict, together: Verdict) -> Verdict:
    """Only the largest burnt patch is measured, and a claim may count others too. ADR 0024.

    `together` is the verdict if any part of the other patches could belong to the claim.
    """
    too_large = verdict.reason in ("exaggerated", "no_change_found")
    if not too_large or together.outcome == "contradicted":
        return verdict
    return Verdict("cannot_tell", "other_fires_nearby")


def compare(claimed: float | None, comparison: str | None, value: float, smallest: float) -> str:
    """What the claim would be worth if exactly `value` had changed."""
    if value < smallest:
        return "no_change_found"
    if claimed is None:
        return "matches"
    ratio = claimed / value if value else math.inf
    too_low = comparison != "more_than"  # "more than X" stays true if the change was larger
    too_high = comparison != "less_than"
    if too_low and ratio < SUPPORTED_FROM:
        return "understated" if ratio < UNDERSTATED_BELOW else "unclear"
    if too_high and ratio > SUPPORTED_TO:
        return "exaggerated" if ratio > EXAGGERATED_ABOVE else "unclear"
    return "matches"


def decide(
    claimed: float | None, comparison: str | None, measured: Measured, smallest: float
) -> Verdict:
    """The estimate decides, unless a value within the bounds gives the opposite verdict."""
    if not measured.low <= measured.best <= measured.high:
        raise ValueError("the estimate must lie between its bounds")
    if measured.visible_share < MIN_VISIBLE_SHARE:
        return Verdict("cannot_tell", "cloud_cover")
    if claimed is not None and claimed < smallest:
        return Verdict("cannot_tell", "too_small_to_see")
    high = math.inf if measured.cut_off else measured.high
    # A range that jumps over the matching values contains the claimed one, so these are enough.
    values = [measured.low, measured.best, high]
    if claimed is not None and measured.low <= claimed <= high:
        values.append(claimed)
    reasons = {compare(claimed, comparison, value, smallest) for value in values}
    reason = compare(claimed, comparison, measured.best, smallest)
    if reason == "unclear" or ("matches" in reasons and len(reasons - {"unclear"}) > 1):
        return Verdict("cannot_tell", "cut_off" if measured.cut_off else "uncertain_measurement")
    doubts = ("unclear" in reasons) + bool(measured.visible_share < NEARLY_ALL_VISIBLE)
    outcome = "supported" if reason == "matches" else "contradicted"
    return Verdict(outcome, reason, ("high", "medium", "low")[doubts])
