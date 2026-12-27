# First run on four real claims, 2026-12-27

The claims in `evals/data/claims_real.json` were labelled before this run. Nothing was changed because of the results. Four claims are too few for a score.

Code version `0.1.0+6cb30b7-dirty` (only the labels were uncommitted).

| Claim | Label | Result | Match |
|---|---|---|---|
| Attabad Lake dried up | contradicted | contradicted, medium confidence. 5% of the water surface lost, likely 0% to 27% | yes |
| Loire ran dry | contradicted | No place found for the whole river. At Saint-Florent-le-Vieil: contradicted, high confidence. 29% lost, likely 15% to 40% | yes, for this place only |
| California reservoirs dry for 15 to 20 years | contradicted | cannot_tell (`date_unclear`) | no |
| Over 300,000 ha burned in Victoria | supported | No place found for the whole state. At Longwood: contradicted, high confidence. 27,134 ha, likely 23,258 to 30,037 ha | **no, a confident wrong verdict** |

Saint-Florent-le-Vieil and Longwood were chosen by hand from the fact-checks, because the search found no usable place. The claims do not name them.

## Why Victoria went wrong

- The burnt patch runs past the right and lower edge of the image window. The measured area is only the part inside, but the code treats it as the whole fire.
- The claim is about a whole state, but it was measured near one village. Nothing warns that the confirmed place is much smaller than the place in the claim.
- Only the largest fire is measured. The reported total adds up several fires.

## Limits

- The Victoria label rests on reported figures, not on the images.
- The California label rests on the fact-check. The images start in 2015, so they cannot show 15 to 20 years.

## What was changed afterwards

No threshold was changed. Two rules were added, see SPEC section 6:

1. **Cut-off fires.** A fire that reaches the edge of the window is only a lower limit, so it can no longer show that a claim is too large.
2. **Regions.** If the claim names something too large to search and one place in it is checked, an area is only a lower limit. A share says nothing about the rest.

| Claim | Label | First run | With both rules |
|---|---|---|---|
| Attabad Lake | contradicted | contradicted | contradicted, same numbers |
| Loire | contradicted | contradicted | cannot_tell (`part_of_region`) |
| California | contradicted | cannot_tell | cannot_tell (`date_unclear`) |
| Victoria | supported | contradicted, high confidence | cannot_tell (`part_of_region`) |

**Fewer verdicts match the labels than before: 1 of 4 instead of 2 of 4.** The wrong confident verdict is gone. The Loire was right before, but from one stretch of a long river.

The development fires were measured again with the first rule: all 30 measurements are the same, and none is cut off. No development claim is about a region. So the scores do not change, but the development set does not test either rule. Only the unit tests and these claims do.

**Still open:** a place just under the 80 km limit is not a region, so checking a village in it is not noticed.
