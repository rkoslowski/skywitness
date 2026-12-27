# 0015: Check forest claims roughly, and only refute clear exaggeration

Date: 27 December 2026. Status: direction accepted by the owner. **The thresholds are waiting for approval.**

## Context

Claims about cleared forest often give a size. The spec planned to measure it with NDVI, a greenness index, on one image before and one after. Tests on up to 45 development places against the Hansen forest map showed four problems:

1. **Greenness hides clearings.** Cleared land is soon covered with grass.
2. **Two images over several years miss them.** In an early test, 18% of the true claims would have been called exaggerated. With one image per year it was 3%.
3. **Whole forests change** from year to year, for example in a drought. With one fixed limit for all places, about 3% of the untouched forest counted as lost. That is often more than the real loss.
4. **Sizes stay rough.** With the chosen method, 71% of the places are within a factor of two of Hansen.

## Decision

- **NDMI instead of NDVI.** It follows the water in the leaves.
- **One image per year,** always from the same season. A place counts if it fell in any of the steps.
- **Falls are measured in spreads,** which means compared with how much the forest at that place usually varies.
- **The thresholds are 5 spreads for the estimate, 6 for the low and 2.5 for the high bound.** With 5, the estimate is neither too large nor too small on average. The bounds are wide on purpose: a tighter high bound of 3 called 4 true claims exaggerated, 2.5 called none.
- **The Hansen tree cover of 2000** decides what is forest, so that fields are left out.
- **The low bound is reduced** by the share of the time between the images that the claim does not cover.
- **A claim is never too small.** There are often several clearings around a place, and a claim may mean one of them. The result is `cannot_tell` with `more_than_claimed`.

## Consequences

- **An exact forest size is practically never `supported`.** The range is too wide. Claims such as "more than 100 hectares" can be.
- **Only clear exaggeration is `contradicted`.** See the [report](../../evals/reports/2026-12-27-forest.md) for how large it must be.
- Hansen is both the source of the tree cover and the reference. PRODES is the independent check, but only for Brazil.
- A check reads up to ten images, so it takes longer than one for a fire or a lake.
- Any loss counts: felling, fire, storm or insects. The images cannot tell them apart, and the answer says so.

## Alternatives

- **Take the size from Hansen:** its authors advise against measuring area by counting pixels, and nothing would be left to test against.
- **No sizes at all:** simpler, but gross exaggeration would pass.
- **Count a loss only if it still shows a year later:** catches more exaggeration, for one more rule and one wrong verdict in 154. Kept as the next step, see the report.
- **Only the largest clearing,** as with fires: wrong for regions where many small farms clear land.
- **A ready-made method such as LandTrendr or a neural network:** needs long image series or a new dependency. Worth another look if forest claims become important.
