# Plan for the second frozen test

Date: 29 December 2026. **Status: ready, but not published and not run.** The program is `evals/final.py`.

The claims were written by a program and only counted. Nobody has opened the files. A checksum of each is in `evals/data/second_test/frozen.json`, and a test compares them.

## Before the run

1. The program is finished. No threshold or rule changes after this point.
2. The section "What we expect" is filled in with `uv run python -m evals.final expect`, from the final version.
3. The owner publishes this plan, **before** the first claim is run.
4. `uv run python -m evals.final test --approved` runs it once.

## What is run

**442 new claims.** None of the events was used before, for development or for testing.

| Kind | Claims | Events |
|---|---|---|
| Fires | 78 | 20 fires from 13 emergencies |
| Lakes | 94 | 24 |
| Forest | 230 | 53 places |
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

To be filled in before publishing. The development scores of the current version are in the [report on better measuring](2026-12-29-better-measuring.md).
