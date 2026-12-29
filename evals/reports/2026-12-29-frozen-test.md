# The frozen test: none of the three goals was reached

Date: 29 December 2026. Version `0.1.0+09c6291`, model `gemma-4-E4B-it-Q4_0`. This is the only run on the test claims. Its rules were [published before](2026-12-29-test-plan.md).

**In short:** Skywitness works for lakes and, with gaps, for fires. It does not work for the size of forest loss. Of 132 confident verdicts, 114 were right and 18 were wrong.

## The main result

315 claims about 74 events. The brackets are 95% intervals, resampled by event.

| Metric | Goal | Expected from development | **Test** | Reached |
|---|---|---|---|---|
| Macro F1 | at least 85% | 51% (42 to 60) | **54% (46 to 62)** | no |
| Wrong confident verdicts | under 5% | 1% (0 to 2) | **6% (3 to 8)** | no |
| Unneeded `cannot_tell` | under 15% | 27% (19 to 35) | **24% (17 to 32)** | no |

- **Macro F1** is the average score over the three verdicts, so a rare verdict counts as much as a common one.
- **We expected to miss two goals and missed all three.** The unexpected miss is the one that matters most: 18 of 315 verdicts were confident and wrong. The goal allowed at most 15.
- **The development claims made the program look safer than it is.** The thresholds were set on them, and there only 1% were confident and wrong.

Two simple rules for comparison. Always saying `contradicted` gets a macro F1 of 21% and is wrong and confident in 54%. Always saying `cannot_tell` gets 12%.

## By type of claim

| Claims | Macro F1 | Wrong confident | Unneeded `cannot_tell` | Macro F1 expected |
|---|---|---|---|---|
| Lakes, 55 claims, 14 events | 86% (73 to 97) | 7% (0 to 16) | 5% (0 to 11) | 93% |
| Fires, 79 claims, 21 events | 76% (61 to 88) | 3% (0 to 6) | 32% (18 to 48) | 87% |
| Forest, 141 claims, 32 events | 23% (16 to 29) | 6% (3 to 10) | 28% (17 to 38) | 13% |

### Against the same model without our measurement

| Claims | Metric | Skywitness | From memory | Looking at two images |
|---|---|---|---|---|
| Lakes | Macro F1 | **86%** | 21% | 49% |
| Lakes | Wrong confident | **7%** | 29% | 51% |
| Fires | Macro F1 | **76%** | 10% | 52% |
| Fires | Wrong confident | **3%** | 11% | 37% |

**Measuring beats asking the model,** for lakes and for fires. Forest never had this comparison.

## What went wrong

**Fires: too many `cannot_tell`.** 25 of 79 claims got no answer. The most common reasons were a fire that reached the edge of the searched area (11) and clouds (8). When it did answer, 52 of 54 verdicts were right.

**Lakes: too confident.** Only 3 of 55 claims got no answer, but 4 verdicts were wrong. In all 4, we measured less water loss than the reference.

**Forest: no useful verdict on size.**

- 78 of 141 claims got `partly_checked`: forest was lost, but we cannot tie it to the claimed number.
- None of the 32 true claims was fully supported.
- 9 verdicts were confident and wrong. In 7 of them we measured far less loss than the reference map.

## Claims that images cannot settle

40 claims whose right answer is `cannot_tell`: 37 got it. 28 were stopped before any image was searched. **3 got a confident verdict, which is wrong by definition.**

## How exact the sizes are

True claims only. Fires are compared with the official map. Lakes and forest are compared with the size in the claim, which is rounded.

| Claims | Measured | Median error | Within 25% |
|---|---|---|---|
| Fires | 20 of 21 | 10.6% | 15 of 20 |
| Lakes | 14 of 14 | 13.4% | 10 of 14 |
| Fires and lakes together | 34 of 35 | 12.8% | 25 of 34 |
| Forest | 31 of 32 | 62.7% | 6 of 31 |

The goal of a median error under 15% was reached for fires and lakes.

## Every wrong confident verdict

The claim name ends with how it was made: `true`, `inflated`, `reduced` or `one_year`.

| Type | Claim | Our verdict | Measured | Claimed |
|---|---|---|---|---|
| Fire | EMSR830-true | contradicted | 15 ha | 640 ha |
| Fire | EMSR832-true | contradicted | 1,119 ha | 2,500 ha |
| Lake | Elephant-Butte-Lake-true | contradicted | 1,235 ha | 2,100 ha |
| Lake | Hartbeespoort-Dam-true | contradicted | 12% | 31% |
| Lake | Hartbeespoort-Dam-reduced | supported | 12% | 10% |
| Lake | O.-C.-Fisher-Lake-true | contradicted | 114 ha | 210 ha |
| Forest | Kratie-true | contradicted | 9 ha | 950 ha |
| Forest | Dawei-one_year | contradicted | 6 ha | 280 ha |
| Forest | Buta-true | contradicted | 1,169 ha | 6,700 ha |
| Forest | Kribi-true | contradicted | 89 ha | 3,200 ha |
| Forest | Zwedru-one_year | contradicted | 102 ha | 3,000 ha |
| Forest | Tarkwa-one_year | contradicted | 95 ha | 960 ha |
| Forest | Braunlage-true | contradicted | 6,008 ha | 19,000 ha |
| Forest | Coos-Bay-inflated | supported | 2,364 ha | 2,200 ha |
| Forest | Forks-inflated | supported | 3,342 ha | 3,000 ha |
| Uncheckable | too_brief-06 | contradicted | 13% | no size |
| Uncheckable | too_brief-10 | contradicted | 0 ha | no size |
| Uncheckable | cloud_cover-08 | contradicted | 0% | no size |

**The pattern:** 12 of the 18 are true claims that we contradicted because we measured too little. Three of them are forest claims about a single year. We have not looked at the images of these places, so we do not know the causes.

## How the run went

- **It was interrupted once.** At 14:43 the computer ran out of memory, after all measurements and all answers of Skywitness were saved. The same command continued, as the plan says. Only the last 73 of 268 comparison answers came after that. No file with finished work changed, and nothing was asked twice.
- **No measurement failed for good,** and the program was not changed during the run.
- **Explanations:** 213 used a sentence by the model. In 53 cases our check refused the model's draft, and a fixed sentence was used.

## Limits

- **The place is given.** It is the one that a user would confirm, so the search for places is not tested here.
- **Not measured:** the time per claim, whether the first place found is right, and attacks, which have their own [report](2026-12-28-attacks.md).
- **Few events:** 21 fires and 14 lakes. The intervals are wide.
- **The reference is not perfect.** For forest it is itself a map made from satellite images.
- **Generated claims are cleaner than real ones.** For real ones see the [report on Set C](2026-12-28-set-c.md).
- **The comparison model is small and local.** A large model could do better.

## What happens now

This stays the official result for this version. The claims are opened now and may be used for development, see [ADR 0025](../../docs/adr/0025-opened-test-set.md). **A new test result needs new events.**

A code audit on the same day, done before this result was known, found bugs that will be fixed in a later version. They are part of the version tested here.

## Repeat it

```
uv run python -m evals.final report     # prints this result from the saved answers, no network
```

Contains modified Copernicus Sentinel data 2017 to 2025. Fire data: © European Union, Copernicus Emergency Management Service. Water data: EC JRC/Google. Forest data: Hansen/UMD/Google/USGS/NASA. Places: © OpenStreetMap contributors, ODbL.
