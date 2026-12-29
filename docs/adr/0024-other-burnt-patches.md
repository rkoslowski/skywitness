# 0024: Do not contradict a fire claim if other burnt patches could explain it

Date: 29 December 2026. Status: accepted by the owner. Replaced on 29 December 2026 by [ADR 0032](0032-add-up-fires.md), which waits for the owner's OK.

## Context

Only the largest burnt patch around a place is measured, because a wide window also holds harvested fields that look a little like burnt ground. A fire can leave several patches, and a claim may count them all. Then "the claimed size is much larger than what the images show" would be wrong, although the program saw the other patches.

The reason to look at this was the Solska Forest fire in the [run on real claims](../../evals/reports/2026-12-28-set-c.md): more than 1,000 ha claimed, 110 ha measured, and several patches in the image.

## Decision

- **The other burnt patches in the window are counted, but not added.** The number is saved as `elsewhere_ha`.
- **A claim that seems too large is not contradicted if the other patches could explain it.** The upper bound of the largest patch plus all other patches is tried as a second upper bound. If the claim is then no longer contradicted, the result is `cannot_tell` with `other_fires_nearby`.
- Other patches never lead to `supported`, and never weaken it. A claim that is too small stays contradicted.

There is no new threshold.

## Evidence

On the 16 development fires, with the same images as before:

- **No verdict of the 62 claims changes,** and no recorded score.
- In 13 of the 14 windows that show a fire, the other patches are small: at most 400 ha, and mostly under 100 ha.
- The exception is Paggaio in Greece, with 5,031 ha of other patches beside a fire of 1,526 ha. Most of it is probably harvested fields.
- True claims made larger: at 2 and 10 times nothing changes. At 3 and 5 times, 13 of 14 are contradicted instead of 14, because of Paggaio.

## Consequences

- Where many fields were harvested, a gross exaggeration can end as `cannot_tell`.
- **The rule does not solve Solska.** Measured once more after the rule was finished, the other patches there add only 106 ha, so the claim is still contradicted. Most of the missing area must be burnt ground that the index does not count.
- **So there is no example yet in which the rule helps.** The development fires show only that it costs little. None of them was wrongly contradicted before. It stays because it follows from what the program itself has seen.

## Alternatives

**Add up patches that lie close together.** Tried on the same development fires, by the largest gap between two patches:

| Gap | Median error | Largest error | True claims right | True claims contradicted |
|---|---|---|---|---|
| not added up | 5.7% | 25% | 11 of 16 | 0 |
| 0.5 km | 3.7% | 88% | 12 of 16 | 0 |
| 1 km | 3.6% | 214% | 12 of 16 | 1 |
| 2 km | 3.4% | 516% | 12 of 16 | 1 |

It helps Keratea, where a patch of 362 ha lies 0.4 km from the largest one. But it adds fields to Paggaio, and distance alone cannot tell the two apart. Telling fields from forest needs a land cover map, which would be a new data source. That belongs to milestone 7.
