# 0019: Take a second image if a verdict is open, and leave out the skeptic

Date: 28 December 2026. Status: accepted by the owner.

## Context

The spec wanted a step that looks for other explanations and may ask for one more measurement. A model would choose it from a fixed list. The spec also says that it stays only if it helps.

We compared 95 development claims about fires and lakes with and without it, see the [report](../../evals/reports/2026-12-28-skeptic.md). With the model choosing, no verdict changed. Always taking a newer image settled 8 of the 12 open claims correctly, but one wrongly.

## Decision

- **No model chooses anything.** The skeptic is left out.
- **A fixed rule takes its place.** If a fire or lake claim is open because the measurement is uncertain or clouds hide too much, the program also measures with the next clear image from after the change.
- **The second measurement counts only if both agree,** which means that their likely ranges overlap, and only if it settles the claim. Otherwise the first one stays.
- **The user sees both.** The answer and the evidence card name the first image and its range.

The rule settled 5 of the 12 open claims correctly and none wrongly.

## Alternatives

- **Always trust the newer image:** 8 right and 1 wrong. In the wrong case the two images disagreed, 1,234 to 3,218 ha against 835 to 1,164 ha.
- **An older image from before, or a wider area:** each settled 4 and none wrongly, but fewer than this rule.
- **Compare with the year before:** spoiled 17 right verdicts. The fixed checks from the spec for season and harvest had the same idea and were not built one by one.

## Consequences

- Only open claims take longer, by one image search and one measurement.
- **The rule was written after we had seen the mistake,** and 12 claims are few. The frozen test set will show whether it holds.
- If two images from soon after a fire share the same error, they agree and are both wrong.
