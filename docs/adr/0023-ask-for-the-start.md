# 0023: Ask the user for the start if a claim names only the end

Date: 29 December 2026. Status: proposed.

## Context

"The fire had burned 50,000 hectares by the end of July 2026" says when a change was over, not when it began. In the [run on real claims](../../evals/reports/2026-12-28-set-c.md), this stopped 9 of 36 claims with `date_unclear`.

It also hid a mistake. For some of these claims the model makes up a start: it read "by June 2022" as 1 to 30 June 2022. Then the wrong period was checked, and nobody was told.

## Decision

- **The user gives the start** when confirming the place. Nothing is measured before that. The user already confirms the place and the dates, so this is no new step.
- **A start that the claim does not name is not used.** If the only date in the text follows "by", "until", "till" or "as of", code removes the start that the model gave.
- **The answer says so:** the claim does not say when it began, the user gave this date, and earlier changes were not looked for.
- A claim without any date still stops with `date_unclear`. A claim about the future stops with `no_scenes`.

No prompt and no threshold was changed.

## Consequences

- **The verdict depends on the start that the user gives.** If the change began earlier, the measurement is too small, and a true claim can be called exaggerated. The answer warns about it, but does not prevent it.
- Someone who does not know the start has to look it up or leave the claim unchecked.
- "By July" without a year is not recognised. Then the model's reading stands, and the user can correct it.
- The start must be in 2017 or later, as for all claims.

## Alternatives

- **Assume a start,** such as the first day of the named month: no extra work for the user. But clearing a forest or drying up a lake often takes years. The program would then contradict true claims without a warning.
- **Never contradict such claims:** safe, but nearly all of them would end as `cannot_tell`.
- **A new prompt:** the model could still make up a date, and all recorded answers would have to be made again.
