# 0014: An outcome for claims that were checked only in part

Date: 27 December 2026. Status: accepted by the owner.

## Context

"A dropped cigarette sparked the wildfire near Volissos" was answered with `supported`, because there was a fire. The text said that the cause was not checked, but the label did not. A list of words for blame and cause catches only some wordings, see [ADR 0013](0013-checkability-gate.md).

## Decision

A new outcome, `partly_checked`, replaces `supported` in two cases:

| Reason | When |
|---|---|
| `change_found` | The claim gives no size, and a change was found. "Dried up" counts as a size. |
| `cause_not_checked` | The size agrees, but the claim uses a word from the list for blame and cause. |

If the checked part is wrong, the whole claim is `contradicted`. If it is unclear, the result is `cannot_tell`. The new outcome has no confidence, because it is not a verdict on the claim.

## Consequences

- **`supported` now always means that a size was compared.**
- Honest claims without a size, such as "A wildfire burned land near Paüls in July 2025", also get `partly_checked`. The code cannot tell them apart from claims about something else. This is the price.
- A claim with a size and a cause in words that are not on the list still gets `supported`. Its text says that the cause is not covered.
- In evals, `partly_checked` counts as a miss if the claim could be checked as a whole, and never as a wrong confident verdict. No recorded development claim gets it, so no score changes.

## Alternatives

- **Only explain it in the text:** done first. Someone who sees only the label is still misled.
- **`cannot_tell`:** hides that a change was found.
- **"Partly supported" as the name:** fact-checkers use such labels for claims that are partly false.
