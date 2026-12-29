# Plan for the second frozen test

Date: 29 December 2026. **Status: ready, but not published and not run.** The program is `evals/final.py`.

The claims were written by a program and only counted. Nobody has opened the files. A checksum of each is in `evals/data/second_test/frozen.json`, and a test compares them.

## Before the run

1. The program is finished. No threshold or rule changes after this point.
2. The section "What we expect" is filled in with `uv run python -m evals.final expect`, from the final version.
3. The owner publishes this plan, **before** the first claim is run.
4. `uv run python -m evals.final test --approved` runs it once.

## What is run

**442 new claims.** None of the events was used before, for development or for testing. But 3 of the 20 fires and 1 of the 24 lakes lie within 15 km of a place that was. They are other events at a similar place, so they may be a little easier.

| Kind | Claims | Events |
|---|---|---|
| Fires | 78 | 20 fires from 13 emergencies |
| Lakes | 94 | 24 |
| Forest | 230 | 51 places |
| Uncheckable | 40 | the same events |

- **Fires** come from Copernicus emergency maps. At most three maps of one emergency are used, and claims from one emergency count as related.
- **Lakes** were named beforehand, 69 of them. Kept were those with a clear loss of water in the JRC data.
- **Forest places** were named beforehand, 55 of them. Kept were those with enough loss on the Hansen map.
- Everything else is as in the [first plan](2026-12-29-test-plan.md): the same steps as a real check, the same two baselines for fires and lakes, and the same rules if something breaks.

## What is reported

1. **The main result, against the goals in the spec:** macro F1, wrong confident verdicts and unneeded `cannot_tell` over all claims, each with a 95% interval, resampled by event.
2. **The same for fires and lakes together.** These are the claims where the program judges a size. Decided now, because forest claims no longer get a verdict on their size, but their labels are about sizes. So the first number is low by design.
3. The same for each type of claim, next to the baselines.
4. The size errors, and every wrong confident verdict, one by one.

Good or bad, all of it is published.

## What we expect

Scores of this version on claims that it was built with. The opened claims are the ones from the first test, used for development since. Intervals: 95%, by event.

| | Goal | Claims we build with, all (324) | Fires and lakes (104) | Opened fires and lakes (134) |
|---|---|---|---|---|
| Macro F1 | at least 85% | 51% (41 to 60) | 91% (83 to 97) | 84% |
| Confident and wrong | under 5% | 0% (0 to 1) | 0% | 2% |
| Unneeded `cannot_tell` | under 15% | 27% (19 to 36) | 15% (6 to 28) | 22% |

**We expect:**

- Over all claims, macro F1 of about 50%, far below the goal. Forest claims are about sizes, and the program no longer judges the size of a forest loss.
- For fires and lakes, results closer to the opened claims than to the others: macro F1 of 75 to 90%, 1 to 5% confident and wrong, 15 to 30% unneeded `cannot_tell`.
- In the first test, the share of confident mistakes was 6% where development had shown 1%. So a rise would be no surprise.

More detail is in the reports on [better measuring](2026-12-29-better-measuring.md) and [better answers](2026-12-29-better-answers.md).
