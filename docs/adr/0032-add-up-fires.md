# 0032: Add up several fires, and search whole regions

Date: 29 December 2026. Status: built, waiting for the owner's OK on the land cover map and the limit of 200 km. Replaces [ADR 0024](0024-other-burnt-patches.md).

## Context

Only the largest burnt patch was measured. News often count all fires of a day or of a province, so many true claims ended as `cannot_tell`. Simply adding all patches was tried before and failed: harvested fields look like burnt ground.

## Decision

**A land cover map tells fields from fires.** We use ESA WorldCover 2021, free and without an account. If a burnt patch lies mostly on farm fields, only its parts off the fields are kept. A fire may still burn some fields.

**Changed fields that touch a burnt patch raise the upper bound.** They burned or they were harvested, and the images cannot tell. This rule was added after a true claim about a fire in Greek farmland (EMSR747) was `contradicted`. It costs three right verdicts in the same sets, which now end as `cannot_tell`. We think a confident mistake is worse.

**The largest fire comes first.** A claim is compared with it. Only if the claim is larger, and not yet supported, are all patches in the window added up. So a claim about one fire is not disturbed by its neighbours.

- The low bound stays that of the largest fire, because the claim may mean only that one.
- If the claim would be contradicted by the largest fire alone, but is open with all of them, the result is `cannot_tell` with `other_fires_nearby`.

**A fire claim may be about a whole region,** up to 200 km wide, such as a province. The user chooses it from the list like any other place. Then:

- all burnt patches inside its border are added up, without the parts on farm fields
- it is measured at 100 m instead of 20 m, because there are up to 25 times as many pixels
- one satellite pass rarely shows a whole region, so several are put together, the closest one first
- the bounds only count ground in and right around the patches, as for a single fire. Dry meadows elsewhere pass the loose threshold too.

The place search now also understands "Zamora province": the map service knows the province only as "Zamora".

## Result

### Claims about one place

141 claims about 37 fires, all of them used for development. Right / wrong and confident / no verdict:

| | Before | Now |
|---|---|---|
| Claims we build with (62) | 50 / 0 / 12 | 50 / 0 / 12 |
| Opened test claims (79) | 58 / 2 / 19 | 60 / 2 / 17 |

Six verdicts changed: four to right, two from right to `cannot_tell`. **So adding up fires helps only a little here,** because nearly all these claims are about one fire. It is meant for claims about several, and the regions below are the better test.

### Whole regions

Compared with a burnt area map from other satellites (MODIS, 500 m). The regions were chosen before measuring. Two are farming regions, where the danger is to call the harvest a fire.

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

Three claims about each of the first six regions (true, 3 times too large, 3 times too small) gave 10 right verdicts, 8 without a verdict and none that was wrong. True claims mostly stay open.

## Consequences

- Every fire check needs a second server, Planetary Computer. If it is down for longer, fires cannot be checked.
- **The field map is from 2021.** Land that has become a field since, or was one before, is judged wrongly. Olive groves, vineyards and pastures are not farm fields on this map.
- A fire that burned mostly fields is measured too small.
- A region takes 2 to 6 minutes.
- Lakes and forest are still checked only up to 80 km.

## Alternatives

- **Add all patches within a distance:** tried in ADR 0024. It helped one fire and spoiled another.
- **Drop a patch that lies mostly on fields as a whole:** tried first. It lost the Paggaio fire, which touches harvested fields.
- **Ask the user whether the claim means one fire or all:** honest, but most readers of a claim do not know either.
