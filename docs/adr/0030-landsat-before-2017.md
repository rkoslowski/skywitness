# 0030: Check older fires and lakes with Landsat

Date: 29 December 2026. Status: built, waiting for the owner's OK on the new data source.

## Context

Claims about changes before 2017 ended as `cannot_tell` with `before_archive`, because Sentinel-2 did not cover the whole world before. The American Landsat satellites have taken images since the 1980s, with the same kinds of light at 30 m instead of 20 m.

## Decision

- **If the first image that is needed lies before 2017, both images come from Landsat.** Never one from each: two kinds of satellite see the same ground a little differently, and that would look like change.
- The earliest date is **1 January 1985**. Earlier claims still end as `before_archive`.
- **Only fires and lakes.** Forest was not tested with it, so forest claims before 2017 stay stopped.
- The images come from Planetary Computer, collection `landsat-c2-l2`, without an account. USGS allows any use and asks for credit.
- Only images with precise positions ("tier 1") are used, and none from Landsat 7 after 31 May 2003, when a broken part left stripes without data.
- **The rules and thresholds are the same as for Sentinel-2.** Nothing was tuned.

## How good is it?

Tested on fires and lakes from 2022 to 2025, because those have reference values. The program was the real one, only told to use Landsat. For each place there are three claims: the true size, 3 times as much, and a third of it.

| | Fires | Lakes |
|---|---|---|
| With a clear image | 33 of 37 | 24 of 25 |
| Median error | 18% | 6% |
| Within 25% of the reference | 25 | 19 |
| True claims: right / wrong / no verdict | 14 / 1 / 22 | 15 / 1 / 9 |
| 3 times the size: right / wrong / no verdict | 27 / 0 / 10 | 18 / 0 / 4 |
| A third of the size: right / wrong / no verdict | 22 / 1 / 14 | 20 / 0 / 5 |

3 of 183 claims got a wrong verdict: two about fires, and one about Hartbeespoort Dam, where floating plants cover the water. That one is wrong with Sentinel-2 too. Fires are measured more roughly than with Sentinel-2.

The lakes only work this well since **the visible share is taken at the lake itself**, not only over the whole window. Before, a cloud over half of a lake counted little if the hills around it were clear: Medina Lake looked 94% visible, but only 45% of the lake was. That rule now holds for Sentinel-2 too.

## Consequences

- The resolution on the evidence card is 30 m for these claims, and the credit names Landsat.
- Older years have fewer satellites, so clouds stop more claims than in this test.
- **There is no test on fires or lakes from before 2017 yet.** The Copernicus EMS maps we may use begin in 2023.

## Alternatives

- **Another water index (MNDWI)** for Landsat, tried on the same lakes with 7 thresholds: a median error of 11 to 16%, not better than the one we have (10 to 16%).
- **NASA's joined Landsat and Sentinel-2 images (HLS):** one source for all years, but only since 2013.
