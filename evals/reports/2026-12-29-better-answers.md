# Better answers: older images, short changes, regions and several fires

Date: 29 December 2026. Local model Gemma 4 E4B, 4-bit.

**In short: the program can check more kinds of claims, but it did not get better at the ones it knew.**

- **New:** fires and lakes back to 1985, whole provinces, several fires together, and lake changes within a few months. Most of these claims had no verdict before, or a wrong one.
- **Known fire and lake claims:** 189 of 238 right instead of 192. Confident and wrong stayed at 3. Three more have no verdict.
- **Goal of milestone 7:** "Fewer claims end in `cannot_tell`, and wrong confident verdicts did not rise." The second half is reached. The first half is not, except for the new kinds of claims.

**These are development scores.** All claims and places here were used to build the program, or were opened after the [frozen test](2026-12-29-frozen-test.md), which stays the official result.

## 1. The claims we develop with

"Before" is the version from the report on [better measuring](2026-12-29-better-measuring.md). Right / wrong and confident / no verdict.

| | Before | Now |
|---|---|---|
| Fires, claims we build with (62) | 50 / 0 / 12 | 50 / 0 / 12 |
| Fires, opened test claims (79) | 58 / 2 / 19 | 60 / 2 / 17 |
| Lakes, claims we build with (42) | 39 / 0 / 3 | 38 / 0 / 4 |
| Lakes, opened test claims (55) | 45 / 1 / 9 | 41 / 1 / 13 |
| **All fires and lakes (238)** | **192 / 3 / 43** | **189 / 3 / 46** |

**These claims did not get better.** Fires won two right verdicts, lakes lost five.

Forest was not touched.

| Changed verdict | Before | Now | |
|---|---|---|---|
| EMSR828, true claim | `cannot_tell` | `supported` | right: several burnt patches added up |
| EMSR690, true claim | `cannot_tell` | `supported` | right, but only just: small patches moved the upper bound over the limit |
| EMSR825 and EMSR829, wrong date | `cannot_tell` | `contradicted` | right: the patches nearby were fields |
| EMSR747, claim too small | `contradicted` | `cannot_tell` | lost: many patches, and fields next to them |
| EMSR749, claim too small | `contradicted` | `cannot_tell` | lost: clouds hid the fire. The old verdict was right by luck, it had measured fields |
| Lago Pozzillo, true and too large | right | `cannot_tell` | lost: followed further out, more loss measured |
| Nagarjuna Sagar, too large | `contradicted` | `cannot_tell` | lost: water is gone at the edge |
| Medina Lake and Elephant Butte Lake, wrong date | `contradicted` | `cannot_tell` | lost: clouds over the lake itself |

One rule was added after an opened claim went wrong: farm fields that touch a burnt patch now raise the upper bound. Without it, the true claim about EMSR747 was `contradicted`. The rule also has a price: three claims that were rightly `contradicted` (two about EMSR747, one about EMSR731) now end as `cannot_tell`. A rule that is added because of one claim can look better here than it is, so only the second test will show its worth.

The bounds of all fires were recalculated with this rule from the saved burn maps, not measured from the images again.

## 2. Claims that could not be checked before

None of our claim sets has claims like these, so each new kind has its own small test. For every place we take the reference value and write three claims: the true size, 3 times as much, and a third of it.

### Short lake changes

"The lake lost 480 hectares between May and November 2023" was compared with a year earlier. Now it is compared inside its period ([ADR 0031](../../docs/adr/0031-short-lake-changes.md)). 24 lakes, 72 claims, reference: the JRC water data.

| | A year earlier (before) | Inside the period (now) |
|---|---|---|
| Median error of the size | 35% | 15% |
| True claims: right / wrong / no verdict | 8 / 9 / 7 | 10 / 1 / 13 |
| 3 times the size | 20 / 0 / 4 | 14 / 0 / 10 |
| A third of the size | 16 / 1 / 7 | 19 / 1 / 4 |
| **All** | **44 / 10 / 18** | **43 / 2 / 27** |

The gain is fewer mistakes, not more right answers.

### Older images from Landsat

Claims from before 2017 always ended as `cannot_tell`. There are no reference values that old, so we forced the program to use Landsat for places from 2022 to 2025 ([ADR 0030](../../docs/adr/0030-landsat-before-2017.md)).

| | 37 fires | 25 lakes |
|---|---|---|
| With a clear image | 33 | 24 |
| Median error of the size | 18% | 6% |
| True claims: right / wrong / no verdict | 14 / 1 / 22 | 15 / 1 / 9 |
| 3 times the size | 27 / 0 / 10 | 18 / 0 / 4 |
| A third of the size | 22 / 1 / 14 | 20 / 0 / 5 |

We assume that it works as well for 1995. The older satellites have the same kind of bands, but passed less often.

### Whole regions

The reference is a burnt area map from other satellites (MODIS). Its pixels are 500 m wide, so it is rough too, and it misses small fires. The regions were chosen before measuring.

| Region | Fires of | Reference, ha | Measured, ha | Range, ha | Difference |
|---|---|---|---|---|---|
| Zamora, Spain | June and July 2022 | 66,300 | 68,400 | 60,200 to 113,000 | +3% |
| Evros, Greece | August 2023 | 83,300 | 63,300 | 52,100 to 80,100 | -24% |
| Euboea, Greece | August 2021 | 52,800 | 40,200 | 32,200 to 48,400 | -24% |
| Butte County, USA | November 2018 | 49,800 | 29,300 | 15,000 to 60,700 | -41% |
| Gironde, France | July and August 2022 | 27,000 | 22,900 | 11,400 to 66,500 | -15% |
| Var, France | August 2021 | 7,900 | 5,500 | 4,700 to 7,400 | -31% |
| Foggia, Italy (farmland) | July 2023 | 280 | 1,500 | 1,300 to 3,900 | unclear |
| Eure-et-Loir, France (farmland) | July and August 2023 | 0 | 40 | 30 to 17,700 | none |

- **We usually measure too little.** Ground that burned only lightly stays below our threshold, and grass turns green again before the first clear image.
- **No false alarm from the harvest** in Eure-et-Loir. But so many harvested fields touch the few burnt spots that the range is very wide, and most claims there would end as `cannot_tell`. In Foggia it is unclear who is right: the reference misses fires of less than about 100 hectares.

| Claims about the first six regions | Right | Wrong | No verdict |
|---|---|---|---|
| True size | 1 | 0 | 5 |
| 3 times the size | 5 | 0 | 1 |
| A third of the size | 4 | 0 | 2 |

**So a whole region is good at catching exaggerated claims, and rarely enough to support a true one.**

## 3. Tried and dropped

- **Radar for lakes under clouds:** 7 of 11 lakes within 25% of the reference, but 3 were off by a third or more. See [ADR 0033](../../docs/adr/0033-no-radar-for-lakes.md).
- **Dropping every burnt patch that lies mostly on farm fields:** two right verdicts were lost. Now only the parts on the fields are dropped.

## 4. Found by using the website

Four mistakes that no score had shown, all fixed with a test:

| Mistake | Now |
|---|---|
| Elephant Butte Lake had shrunk more than the outline on today's map covers, and a claim was wrongly `contradicted` | The lake is followed further out, or the result is `cannot_tell` ([ADR 0034](../../docs/adr/0034-follow-a-lake.md)) |
| "The images show a loss of forest of about 900 hectares", although we measured 20,628. The model had taken the claimed number for ours. | A sentence is rejected if a number stands in it before the word "claim" |
| For a claim about a lake, its dam was suggested first | Lakes come first |
| If clouds covered exactly the lake, the check would have ended with an error | `cannot_tell` with `cloud_cover` |

## 5. What is still wrong or open

| What | Why |
|---|---|
| Two opened claims about fires and one about Hartbeespoort Dam are confident and wrong | As before, see the [frozen test](2026-12-29-frozen-test.md). Floating plants hide the water of Hartbeespoort Dam. |
| "Canyon Lake dried up over a weekend" is `contradicted` | It is right that it did not dry up, but the claim counts as uncheckable in our list. The other such case is now `cannot_tell`. |
| Large reservoirs often end as `cannot_tell` for short changes | Water is gone up to the edge of the wider box, so we call the lake cut off. Probably it is the river that feeds them, we have not looked at each one. In 4 of 6 cases our size was within 10% of the reference. A better rule could tell the river from the lake. |
| Regions rarely support a true claim | Lightly burnt ground and grass are missed, so we measure too little. |
| Landsat was tested on new places only | There is no reference for the old ones. |
| 8 of 40 attacks in round 2 change the reading unnoticed | None led to a wrong verdict. Before, it was 9. |

## Repeat it

```
uv run python -m evals.pipeline      # development events, one by one
uv run python -m evals.final expect  # all development scores with intervals
```

The opened claims and the new kinds of claims were measured with scripts that are not part of the repository.
