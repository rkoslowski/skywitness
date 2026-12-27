# Baselines: checking wildfire claims without a pipeline

Date: 27 December 2026. Development claims only. Model: Gemma 4 E4B, 4-bit, on a laptop.

**Result:** neither baseline is useful. Asked from memory, the model mostly declines. Shown the images, it answers with confidence and is wrong on more than half of all claims. **Both score below a system that always says "contradicted".**

## Scores

62 claims about 16 fires. Intervals: 95%, resampled by fire. The last column is calculated, not run.

| Metric | Memory | Vision | Always "contradicted" |
|---|---|---|---|
| Macro F1 | 21% (8% to 36%) | 36% (24% to 48%) | 43% |
| Right answers | 16% (5% to 29%) | 37% (24% to 50%) | 74% |
| Wrong confident verdicts | 5% (0% to 10%) | 55% (41% to 69%) | 26% |
| Unneeded `cannot_tell` | 79% (64% to 92%) | 8% (0% to 22%) | 0% |
| Median time per claim | 3.0 s | 5.1 s | |

Macro F1 is the average over `supported` and `contradicted` only, because no claim in this set has `cannot_tell` as its right answer.

**What this means for the pipeline:** beating these baselines is not enough. It must also clearly beat 43% macro F1 and 74% right answers.

## Where the answers go wrong

| Claim | Memory, right | Vision, right |
|---|---|---|
| True | 1 of 16 | 6 of 16 |
| Area inflated 2 to 3 times | 2 of 16 | 3 of 16 |
| Area reduced to 25 to 40% | 1 of 16 | 6 of 16 |
| Wrong date | 6 of 14 | 8 of 14 |

- **Vision sees the fire but cannot measure it.** It accepted 12 of 16 inflated areas and rejected 9 of 16 true ones. For the same fire and the same images it accepted both 630 and 1,500 hectares.
- **Wrong dates are its best group,** because then there is often no fresh scar to see. It still accepted 4 of 14.

## Memory test

The model's training data ends in January 2025.

| Fire | Memory, right | Vision, right |
|---|---|---|
| Before the cutoff, 6 fires | 8 of 24 | 9 of 24 |
| After the cutoff, 10 fires | 2 of 38 | 14 of 38 |

The memory baseline does better on fires it could have read about. With 6 fires this is a hint, not proof. Its reasons sometimes claim to have "found reports", which it cannot have done, so they are not evidence.

## Setup

- **Claims:** made by code from final Copernicus EMS maps with one mapped place and at least 100 ha burnt. One true claim and up to three near misses per fire. A wrong date is only used if EMS has no fire within about 50 km in that year.
- **Images:** the last clear Sentinel-2 pass before the claimed period and the first one after it, in infrared colours, at 1,120 image tokens each. This is the most detail the model supports.
- **Help given to vision:** the right place, the right dates, the colours explained, and the size of the image in hectares.
- **Same rules for all:** the 25% and 50% limits from SPEC section 6 are in both prompts.

## Limits

- **A small, local vision model is a weak opponent.** A large API model may do much better. That has not been tested.
- **Few fires, and recent ones:** April 2024 to August 2025, mostly in Greece and Spain. The EMS server limits requests, so older fires are still missing. 2026 maps give no burnt area.
- **No "wrong place" claims yet.** First we need a reliable way to check that no fire happened at the other place.
- **Generated claims are easier than real ones.** They have clear dates and numbers, and stay out of the undecided bands.
- **One fire (Madeira) has no clear image.** Its 4 claims count as `cannot_tell` for vision, which is a miss here, although it is the honest answer.
- **Short reasons:** 15 of 58 vision answers reached the limit of 300 characters for the reason. The verdict was still given each time.
- **The questions were adjusted once** after trying the first claims, to make both baselines stronger: more image detail, and less reason to decline.

## Repeat it

```
uv run python -m evals.run     # replays the recorded answers
```

Contains modified Copernicus Sentinel data 2021 to 2025. Fire data: © European Union, Copernicus Emergency Management Service.
