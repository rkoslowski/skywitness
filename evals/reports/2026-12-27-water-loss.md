# Water loss: 11 reservoirs compared with JRC Global Surface Water

Date: 27 December 2026. Development reservoirs only.

**Older method.** Since 29 December 2026, water is found with near-infrared light instead ([ADR 0027](../../docs/adr/0027-water-without-mud.md)). `python -m evals.water` prints the new numbers: the typical error is 13%, 10 of 11 reservoirs are within 25%, and the range holds the JRC value for 9 of 11.

**Result:** the lost area is within 25% of the JRC value for all 11 reservoirs. The typical error is 14%. **The low to high range contains the JRC value for 9 of 11.** It is at least 20% wide on each side. Without that margin it was 3 of 11.

## The idea

Water reflects some green light and absorbs almost all shortwave infrared. **MNDWI** compares the two: above zero is water, below zero is land. We count the water pixels in two images and subtract.

**The season matters.** Most reservoirs fill and empty every year. So both images come from the same time of year. A claim about a single month is compared with the year before.

## Results

| Reservoir | Before | After | Visible | JRC loss, ha | Measured | Low to high | Error | JRC loss | Measured | Low to high |
|---|---|---|---|---|---|---|---|---|---|---|
| Barrage Al Massira | 2022-06-30 | 2024-06-29 | 99% | 1,624 | 1,378 | 1,102 to 1,653 | -15% | 69% | 64% | 51 to 77% |
| Barrage Bin el Ouidane | 2023-05-31 | 2024-05-27 | 84% | 443 | 336 | 268 to 403 | -24% | 33% | 24% | 20 to 29% |
| Embalse Paso Severino | 2022-04-20 | 2023-04-20 | 100% | 755 | 741 | 593 to 889 | -2% | 61% | 58% | 46 to 70% |
| Canyon Lake | 2022-02-28 | 2024-02-23 | 99% | 887 | 714 | 571 to 857 | -19% | 28% | 23% | 18 to 27% |
| Medina Lake | 2022-02-28 | 2024-02-23 | 99% | 612 | 512 | 409 to 614 | -16% | 68% | 62% | 49 to 74% |
| Presa Vicente Guerrero | 2022-01-31 | 2024-02-05 | 99% | 11,962 | 11,114 | 8,891 to 13,336 | -7% | 56% | 54% | 43 to 64% |
| Lake Itezhi-Tezhi | 2023-11-28 | 2024-12-07 | 81% | 14,318 | 16,762 | 13,409 to 20,114 | +17% | 50% | 54% | 43 to 65% |
| Clanwilliam Dam | 2022-03-26 | 2023-03-31 | 100% | 273 | 260 | 208 to 312 | -5% | 36% | 37% | 29 to 44% |
| Barrage Mohammed V | 2023-07-29 | 2024-07-26 | 100% | 1,373 | 1,562 | 1,250 to 1,874 | +14% | 64% | 79% | 64 to 95% |
| Choke Canyon Reservoir | 2022-03-30 | 2024-04-03 | 100% | 1,704 | 1,543 | 1,234 to 1,851 | -9% | 28% | 25% | 20 to 31% |
| Lake Corpus Christi | 2022-11-30 | 2024-11-24 | 80% | 2,509 | 2,574 | 2,004 to 3,089 | +3% | 38% | 45% | 36 to 54% |

| Summary | |
|---|---|
| Reservoirs measured | 11 of 11 |
| Median absolute error, lost hectares | 13.8% |
| Largest error | 24.2% |
| Median difference in percent lost | 5.1 points |
| JRC value inside our range | 9 of 11 |

## Why two signs of water are used

The plan was MNDWI alone. At Barrage Mohammed V it failed: sunlight was reflected off the lake straight into the satellite. This is called **sun glint**. It makes water bright in shortwave infrared, so 1,300 ha of open water looked like land, and the measured loss was 74% too small.

Every Sentinel-2 image also has a scene classification, a map of clouds, plants, water and more. It still saw the lake. We compared three ways on all reservoirs:

| A pixel is water if | Largest error | Within 25% |
|---|---|---|
| MNDWI says so | 74% | 10 of 11 |
| The scene classification says so | 27% | 10 of 11 |
| **Either says so** | **24%** | **11 of 11** |

This choice was made on the same 11 reservoirs, and mainly one of them decides it. The reason is physical, so we expect it to hold elsewhere.

## Why the range has a margin of 20%

At first the range only covered doubt at the shore line. It ignored that two satellites on two days never see quite the same lake, so it was far too narrow. Now the bounds are at least a fixed share away from the estimate. This is what each margin does to the 42 claims of the [pipeline test](2026-12-27-pipeline.md):

| Margin | JRC value inside, 11 true claims | Right verdicts | Macro F1 | Unneeded `cannot_tell` |
|---|---|---|---|---|
| None | 4 of 11 | 38 of 42 | 93% | 10% |
| 15% | 6 of 11 | 38 of 42 | 93% | 10% |
| **20%, in use** | **9 of 11** | **38 of 42** | **93%** | **10%** |
| 25% | 9 of 11 | 35 of 42 | 84% | 17% |
| 30% | 10 of 11 | 34 of 42 | 80% | 19% |
| 35% | 11 of 11 | 31 of 42 | 64% | 26% |

No margin led to a wrong confident verdict. With 20%, no verdict changes, and 8 of 42 lose one level of confidence.

**The choice was made after seeing this table,** and 20% is just below the point where true claims become `cannot_tell` (21%). A stricter rule that allows for having only 11 lakes gives about 24%. The owner chose 20%, because a wider margin loses right answers and prevented no error here.

A margin on the water area of each image, instead of on the loss, was also tried. It lost more right answers for the same coverage.

## Limits

- **The range is likely, not certain.** 2 of 11 lakes are outside it, and the evidence card says so.
- **The margin does not help when we measure no loss,** because 20% of zero is zero.
- **We measure a little less loss than JRC in 8 of 11 cases.** JRC uses 30 m Landsat images from other days of the month.
- **JRC is not perfect truth either.** It misses narrow arms, and muddy shores are hard for every method.
- **Three reservoirs have no clear image before the wanted day,** so the first clear one after it was used, at most 7 days later.
- **11 reservoirs in 6 countries,** 4 of them in Texas.

## How the reservoirs were chosen

50 names from regions with droughts, written down from general knowledge before any data was read. The split into development and test uses only the location. For the development half, code took the same month in two years with the largest loss: at least 100 ha and 25%. JRC had to see at least 98% of the area in both months. 8 development reservoirs had no such loss and were left out. The test half has not been measured.

The JRC file server was closed on this day, so the monthly maps for 2022 to 2024 came from the mirror that the JRC download page links to.

## Repeat it

```
uv run python -m evals.water              # print the table from the stored measurements
uv run python -m evals.water --measure    # read the images again, about 1 minute
```

Contains modified Copernicus Sentinel data 2022 to 2024. Water reference: EC JRC/Google, Pekel et al. 2016. Lake outlines: © OpenStreetMap contributors.
