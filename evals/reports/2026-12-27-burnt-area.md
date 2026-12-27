# Burnt area: 15 fires compared with the official maps

Date: 27 December 2026. Development fires only. Thresholds unchanged: 0.27 (burnt) and 0.10 (loose). **Later replaced:** this report is about the plain index dNBR. The one in use is RdNBR, see [ADR 0012](../../docs/adr/0012-relative-burn-index.md).

**Result:** the typical error is 11%, and 13 of 15 fires are within 25% of the Copernicus EMS value. The worst is 40% too small. **The main weakness is not the low bound. It is fires in sparse, dry vegetation, which we measure too small.**

## The idea in short

Healthy plants reflect a lot of near-infrared light, and burnt ground reflects more shortwave infrared. The burn index **NBR** puts both into one number: high for dense green plants, near zero for dry or sparse ones, and lower still for burnt ground.

We subtract NBR after the fire from NBR before it. The fall is called **dNBR**. A pixel counts as burnt if it fell by at least 0.27.

- **Estimate:** pixels with a fall of 0.27 or more, scaled up for pixels hidden by cloud.
- **Low bound:** the same pixels, not scaled up.
- **High bound:** pixels with a fall of 0.10 or more, scaled up.

## Which dates are fair

A fire can grow after a map is made, plants regrow, and farmers harvest. So the dates matter as much as the threshold. We used two rules:

| Rule | Before | After | What it tests |
|---|---|---|---|
| **Map** (main result) | Last clear pass before the day the fire started | First clear pass on or after the day of the final EMS image | The measuring itself. Both sides show the same state of the fire. |
| **Claim** | Last clear pass before the claimed period | First clear pass on or after its last day | What the pipeline will do. A claim often names only a month. |

"Clear" means at least 80% of the mapped area is visible. We search up to 30 days. No date was chosen by looking at the result.

## Results with map dates

Areas in hectares. "In range" says whether the EMS value lies between our low and high bound.

| Fire | Before | After | Visible | EMS | Measured | Low to high | Error | In range |
|---|---|---|---|---|---|---|---|---|
| Tàrbena (EMSR719) | 2024-04-09 | 2024-04-24 | 90% | 628 | 510 | 459 to 679 | -19% | yes |
| Stimagka (EMSR737) | 2024-07-08 | 2024-07-16 | 100% | 536 | 443 | 443 to 646 | -18% | yes |
| Petries (EMSR743) | 2024-07-28 | 2024-08-02 | 100% | 784 | 763 | 762 to 871 | -3% | yes |
| Agia Paraskevi (EMSR745) | 2024-08-04 | 2024-08-09 | 100% | 976 | 582 | 582 to 962 | -40% | above |
| Central Madeira (EMSR748) | | | | 5,104 | no clear image | | | |
| Paggaio (EMSR749) | 2024-08-17 | 2024-09-06 | 89% | 1,526 | 1,586 | 1,405 to 4,283 | +4% | yes |
| Biebrza National Park (EMSR801) | 2025-03-29 | 2025-04-23 | 96% | 175 | 149 | 142 to 537 | -15% | yes |
| Thymari (EMSR807) | 2025-06-25 | 2025-06-28 | 100% | 250 | 183 | 183 to 285 | -27% | yes |
| Agia Fotia (EMSR809) | 2025-06-30 | 2025-07-05 | 100% | 480 | 510 | 509 to 700 | +6% | below |
| Paüls (EMSR812) | 2025-07-05 | 2025-07-13 | 97% | 2,034 | 2,192 | 2,132 to 2,816 | +8% | below |
| Kastania (EMSR815) | 2025-07-21 | 2025-07-26 | 94% | 1,579 | 1,630 | 1,534 to 1,880 | +3% | yes |
| Navaluenga (EMSR817) | 2025-07-14 | 2025-07-29 | 99% | 1,351 | 1,163 | 1,148 to 1,558 | -14% | yes |
| Kythira (EMSR818) | 2025-07-25 | 2025-08-02 | 99% | 2,812 | 2,872 | 2,832 to 3,131 | +2% | below |
| El Arenal (EMSR826) | 2025-07-24 | 2025-08-20 | 88% | 1,782 | 1,982 | 1,744 to 2,293 | +11% | yes |
| Keratea (EMSR828) | 2025-08-07 | 2025-08-12 | 100% | 1,581 | 1,279 | 1,278 to 1,883 | -19% | yes |
| Volissos (EMSR834) | 2025-08-11 | 2025-08-17 | 96% | 6,656 | 6,982 | 6,712 to 7,948 | +5% | below |

| Summary | Map dates | Claim dates |
|---|---|---|
| Median absolute error | 11.2% | 11.0% |
| Median signed error | -2.8% | -3.5% |
| Largest error | 40.3% | 77.3% |
| Within 15% of EMS | 9 of 15 | 10 of 15 |
| Within 25% of EMS | 13 of 15 | 10 of 15 |
| EMS value in our range | 10 of 15 | 9 of 15 |

Madeira has no clear image in the 30 days after its map. The honest answer there is `cannot_tell`.

## Why some fires are wrong

We looked at the images of the largest errors.

**1. Sparse, dry vegetation is measured too small.** Agia Paraskevi (-40%), Thymari (-27%), Keratea (-19%) and Navaluenga (-14%) had few green plants before the fire: NBR was below 0.12. An index that starts low cannot fall far. The scars are easy to see, and our map finds their outline, but many pixels inside fall by less than 0.27.

| NBR before the fire | Fires | Median error, map dates | Median error, claim dates |
|---|---|---|---|
| Below 0.12 | 4 | -23% | -45% |
| 0.12 or more | 11 | +3% | +4% |

The fires in each group differ slightly between the two rules, because the images differ.

**2. Fields and cloud edges look burnt.** Harvested fields and thin cloud also lower the index. At Paggaio they push the high bound to 2.8 times the EMS value.

**3. One good result is luck.** Biebrza looks only 15% off. Counted by hand with a box around the scar, only 60 of the 142 visible hectares are in it. The other 82 are fields and cloud edges. Two errors cancel out.

**4. A longer gap makes it worse.** With claim dates, crops were harvested between the images at Kastania (+33%). At Biebrza, thin cloud hides part of the scar and the rest shows a weaker change (-77%), although 82% of the whole area was visible. The visible share does not say whether the *scar* was visible.

## Is the low bound too high?

Yes, but only slightly. The EMS value was below our low bound for 4 of 15 fires with map dates, by 1 to 6%. The reason is simple: with a clear sky the low bound equals the estimate, so there is no room below it.

We tried stricter thresholds for the low bound only. The estimate and the high bound stay the same. The last three columns use the claims in `claims_dev.json` with the rules of SPEC section 6. "False areas" are the inflated and reduced claims. No option gave a wrong verdict: every claim that is not right got `cannot_tell`.

Map dates:

| Low bound at dNBR | EMS not below low | Mean low / EMS | True claims right | False areas right |
|---|---|---|---|---|
| 0.27 (now) | 11 of 15 | 89% | 10 of 15 | 27 of 30 |
| 0.28 | 13 of 15 | 86% | 10 of 15 | 27 of 30 |
| **0.30** | **15 of 15** | **81%** | **10 of 15** | **27 of 30** |
| 0.32 | 15 of 15 | 77% | 9 of 15 | 27 of 30 |
| 0.35 | 15 of 15 | 70% | 8 of 15 | 26 of 30 |
| 0.44 | 15 of 15 | 51% | 5 of 15 | 22 of 30 |

Claim dates:

| Low bound at dNBR | EMS not below low | Mean low / EMS | True claims right | False areas right |
|---|---|---|---|---|
| 0.27 (now) | 10 of 15 | 83% | 8 of 15 | 24 of 30 |
| 0.28 | 11 of 15 | 80% | 8 of 15 | 24 of 30 |
| **0.30** | **14 of 15** | **76%** | **8 of 15** | **24 of 30** |
| 0.32 | 15 of 15 | 72% | 8 of 15 | 24 of 30 |
| 0.35 | 15 of 15 | 65% | 6 of 15 | 23 of 30 |
| 0.44 | 15 of 15 | 48% | 3 of 15 | 19 of 30 |

As a check, we chose the threshold without one fire and tested it on that fire, for each fire in turn. The left-out fire was covered 15 of 15 times with map dates, and 14 of 15 with claim dates.

## Proposals

Proposals 1 and 2 were accepted later the same day. The tables above show the values before that change.

1. **Low bound at 0.30 instead of 0.27.** It gives an honest range and costs no right answer here. It also **changes no verdict here**, so expect a better evidence card, not a better score.
2. **Compare the whole range with the claim, not only its two ends.** SPEC section 6 says `cannot_tell` if the bounds "would give opposite verdicts". If only the ends are checked, a very low bound can jump past the matching band, and a *wider* range then gives a *more confident* answer. This report already uses the whole range.
3. **Look at sparse vegetation next.** It explains 3 of the 5 true claims that got `cannot_tell` with map dates (the other 2 are Paggaio and Biebrza, with their high bounds). Known variants of dNBR divide the fall by the index before the fire, so that a fall from a low start counts for more. This was not measured for this report. It would change the method, so it needs its own test and an ADR.

## Limits

- **15 fires are few:** 10 in Greece, 4 in Spain, 1 in Poland. Thymari and Keratea are neighbours, so they are not fully independent.
- **0.30 was chosen on the same fires that it is judged on,** and it has no spare margin: Paüls and Agia Fotia need almost exactly that.
- **The EMS maps are not perfect truth.** Many use sharper images, and people or software draw their outlines differently. A few percent of difference proves nothing.
- **A small total error can hide mistakes,** as Biebrza shows. We compared areas, not outlines.
- **Wrong-date claims are not in the tables.** They need measurements in other years.

## Repeat it

```
uv run python -m evals.areas              # print all tables from the stored measurements
uv run python -m evals.areas --measure    # read the images again, about 2 minutes
```

A second full run gave identical numbers. Scene IDs and areas for every threshold are in `evals/data/areas_dev.json`.

Contains modified Copernicus Sentinel data 2024 and 2025. Fire data: © European Union, Copernicus Emergency Management Service.
