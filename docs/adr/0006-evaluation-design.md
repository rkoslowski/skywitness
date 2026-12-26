# 0006: Evaluation design

Date: 26 December 2026. Status: accepted.

## Context

Real labelled claims are rare, reference maps have errors, and models may remember famous events. The certainty of a result depends on the number of separate events, not the number of claims.

## Decision

- Generate about 350 claims from 100 events, and add uncheckable claims, real claims and attacks.
- Split by event and region, half development and half test. Freeze the test set in milestone 3 and run it once at the end.
- Fix the tolerance in advance: within 25% is supported, more than 50% off is contradicted, and anything between is `cannot_tell`. It may change once, using development events only.
- Calculate confidence intervals by resampling events.
- Compare with the same model without imagery, and with a vision model given both images.
- Score events before and after the model's training cutoff separately.

## Consequences

- Expect an interval of roughly ±8 points on macro F1. Small improvements cannot be proven.
- Generated claims avoid the undecided bands, so they are easier than real ones. Set C shows by how much, but 40 claims give only a rough idea.
- For forest, results show agreement with Hansen and not true accuracy.
- Reservoir claims after 2024 cannot be scored against JRC.
