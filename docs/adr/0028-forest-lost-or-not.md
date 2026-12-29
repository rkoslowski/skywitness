# 0028: Say only whether forest was lost, not how much

Date: 29 December 2026. Status: accepted by the owner. Replaces the rules about size in [ADR 0015](0015-forest-claims.md), and [ADR 0022](0022-forest-map-too-small.md).

## Context

Forest was the weakest claim type in the [frozen test](../../evals/reports/2026-12-29-frozen-test.md): 24 of 141 claims right, and 9 of the 15 confident mistakes on fires, lakes and forest. All nine come from the size, or from "no loss found".

We tried 23 ways to measure the loss, on 97 periods at 52 places with at least 50 ha of loss on the Hansen map:

| Method | Median error, development places | Median error, opened test places |
|---|---|---|
| NDMI falls by 5 spreads (used until now) | 49% | 46% |
| NBR falls by 0.30 (the best one) | 38% | 28% |
| Two bands and two indices, three of four agree | 97% | 43% |
| Compared with the rest of the forest on the same day | 39% | 70% |

Even the best one is within 25% of the map in only about a third of the places. A claim needs about that to be `supported`.

**Whether forest was lost is much clearer.** In the same 97 periods, even the low bound was above the smallest change we accept in 88.

## Decision

- **A forest claim is never `supported` and never `contradicted`.**
- **If even the low bound shows a loss, the result is `partly_checked`:** `change_found` without a claimed size, `size_not_confirmed` with one. The measured size is still shown, with its wide range, but not compared with the claim.
- **Otherwise the result is `cannot_tell`,** with the new reason `no_clear_loss`. The old rule called this `contradicted`. On all claims so far that was right 5 times and wrong 2 times, which is not good enough.
- The smallest change stays 5 ha, or 0.2% of the forest in the window. The method stays NDMI, because its low bound is what now decides.

There is no new threshold.

## Consequences

- **Exaggerated forest claims are no longer caught.** A claim of ten times the real loss gets the same answer as a true one. The answer says that the size was not judged.
- **The scores on forest claims get worse,** because their labels are about sizes, and `partly_checked` counts as a miss. The labels stay as they are, so that nothing looks better than it is.
- `more_than_claimed`, `more_than_forest_map` and three special rules are gone.
- We still miss losses. In squares of 5 km with at least 20 ha of loss on the map, we see it in 81%. That is why "no clear loss" refutes nothing.
- In squares where the map shows less than 1 ha, we report a loss in 2 of 44.

## Alternatives

- **Change to NBR:** a smaller error, but still too large to judge a claim.
- **Contradict only gross exaggeration:** this was the old rule, and 5 of the 15 claims that it called exaggerated in the opened test set were true.
- **Use the yearly loss of the Hansen map as the answer:** then nothing would be left to test against, and it ends in 2025.
