# 0027: Tell water from mud with near-infrared light

Date: 29 December 2026. Status: built, waiting for the owner's OK. Replaces the water rule in SPEC section 5.

## Context

Until now, a pixel was water if its MNDWI was above 0, or if the scene classification of the satellite data said water. MNDWI compares green light with shortwave infrared (B11). In the [frozen test](../../evals/reports/2026-12-29-frozen-test.md), 4 of 55 lake claims got a confident wrong verdict.

The reason is mud. The ground that a shrinking lake leaves behind is wet, and wet mud is dark in shortwave infrared, just like water. So the old rule still saw water where there was none, and the loss came out too small. The scene classification makes the same mistake.

Near-infrared light (B8A) is different: water absorbs it, but mud and floating plants reflect it. NDWI compares green with near-infrared.

## Decision

- **A pixel is water if its NDWI is above 0.** The scene classification is not used for this any more.
- The threshold is the plain one: green and near-infrared are equal. It was not tuned.
- The range is made as before, with 0.1 above and below the threshold.

## Result

The first two rows are claims. The opened test claims are used for development now ([ADR 0025](0025-opened-test-set.md)), so none of this is a test result.

| | Before | After |
|---|---|---|
| 42 development claims: right, wrong and confident | 38, 0 | 39, 0 |
| 55 opened claims: right, wrong and confident | **48**, 4 | 45, **1** |
| Water area against JRC, development, median error | 5.7% | 5.2% |
| Water area against JRC, opened test, median error | 8.6% | 4.9% |
| Lost area against JRC, median error | 13% | 13% |
| Lake area against water gauges in Texas, median error | 6.1% | 3.7% |
| Lake area against water gauges in Texas, largest error | 39% | 12% |

**This is a trade:** three confident mistakes less, and three right answers less. We take it, because a wrong confident verdict is the worst thing this program can do.

## Consequences

- **More lakes get `cannot_tell`:** 9 of the 55 opened claims instead of 3. At Lake Travis and Nagarjuna Sagar, many pixels are close to the threshold, so the range is wide.
- One confident mistake is left: Hartbeespoort Dam, which is covered with floating plants. They hide the water in every index we tried.
- Sun glint, which is sunlight mirrored by the water, is no problem at Lake Mohammed V, where the old rule needed the scene classification.

## Alternatives

Tried on the same stored images:

| Rule | Development claims, macro F1 | Opened claims, right | Wrong and confident |
|---|---|---|---|
| **NDWI above 0** | **96%** | **45** | **1** |
| Near-infrared below 0.15 | 92%, with 2 wrong | 50 | 3 |
| Several indices that vote | 83 to 88% | not better | |

The near-infrared rule finds more, but it needs a new limit and is wrong more often.
