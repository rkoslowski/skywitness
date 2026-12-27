# 0013: Checkability gate

Date: 27 December 2026. Status: accepted by the owner.

## Context

Some claims cannot be settled with free satellite images, however good the measurement is. Until now most of these were noticed late or not at all. "The lake was dry for two days" was compared with an image that could be 30 days away.

## Decision

A step of pure functions, `claims/checkability.py`, runs after the user confirms the place and before any image is searched. It either stops the check with a reason, or lets it through. It stops:

| Reason | When |
|---|---|
| `too_small_to_see` | The claimed change is under 5 ha. For a lake from the map, also if the claimed share of its box, or its whole box, is under 5 ha. |
| `too_brief` | A lake state lasted less than 5 days, because Sentinel-2 passes about every 5 days. Fires are exempt: a burn scar stays visible for months. |
| `before_archive` | The image needed from before the change of a lake would be older than 2017. |

- **Code reads the length from the text,** such as "for two days". The prompt for the model stays the same. "In two days" says how fast something happened, so it does not count.
- **Blame and cause.** Before the gate, when the claim is read, a list of words such as "caused by" or "to blame" stops claims that give no size, with `not_physical`. Confirming the fire would look like confirming the blame. The list misses other wordings, see the [report](../../evals/reports/2026-12-27-checkability.md). So the answer also says what was checked, and a claim checked only in part has its own outcome, see [ADR 0014](0014-partly-checked.md).
- **Only a part.** If the user marks or searches another place, and the searched area covers less than half of the place that the claim names, the measured area counts only as a lower limit. This does not stop the check. Until now, this rule applied only to places over 80 km.
- **When in doubt, let it through.** A stop is final, and a measurement can still say `cannot_tell`.

## Consequences

- These claims get an answer at once instead of after about a minute.
- **Cloud is not predicted.** Claims about cloudy periods pass the gate, and the image search stops them. Its reason is now `cloud_cover` if there were images that show too little of the place, and `no_scenes` if there were none.
- States that lasted 5 to 30 days can still be compared with an image from the wrong day.
- The limits of 5 days and one half were set by reasoning, not by tuning.
- A claim without a date still stops. A date added by the user would no longer be the claim's own.

## Alternatives

- **Predict cloud from the scene metadata:** in all 5 development cases without a clear image, the metadata listed an almost cloud-free tile, as it did where measuring worked. A tile is 110 km wide, much larger than a place.
- **Predict cloud from a climate map:** needs a new data source and only gives averages.
- **A new prompt for claims about blame:** could catch more wordings, but all model answers would have to be recorded again. The owner chose the word list.
- **Let the model judge whether a claim can be checked:** breaks the rule that code decides.
- **Ask the model for the length:** needs a new prompt, and all recorded answers again.
