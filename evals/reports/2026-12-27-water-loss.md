# Water loss: 11 reservoirs compared with JRC Global Surface Water

Date: 27 December 2026. Development reservoirs only.

**Result:** the lost area is within 25% of the JRC value for all 11 reservoirs. The typical error is 14%. **Our low to high range is too narrow:** it contains the JRC value for only 3 of 11.

## The idea

Water reflects some green light and absorbs almost all shortwave infrared. **MNDWI** compares the two: above zero is water, below zero is land. We count the water pixels in two images and subtract.

**The season matters.** Most reservoirs fill and empty every year. So both images come from the same time of year. A claim about a single month is compared with the year before.

## Results

| Reservoir | Before | After | Visible | JRC loss, ha | Measured | Low to high | Error | JRC loss | Measured | Low to high |
|---|---|---|---|---|---|---|---|---|---|---|
| Barrage Al Massira | 2022-06-30 | 2024-06-29 | 99% | 1,624 | 1,378 | 1,361 to 1,382 | -15% | 69% | 64% | 64 to 64% |
| Barrage Bin el Ouidane | 2023-05-31 | 2024-05-27 | 84% | 443 | 336 | 277 to 341 | -24% | 33% | 24% | 24 to 25% |
| Embalse Paso Severino | 2022-04-20 | 2023-04-20 | 100% | 755 | 741 | 727 to 758 | -2% | 61% | 58% | 57 to 59% |
| Canyon Lake | 2022-02-28 | 2024-02-23 | 99% | 887 | 714 | 680 to 737 | -19% | 28% | 23% | 22 to 23% |
| Medina Lake | 2022-02-28 | 2024-02-23 | 99% | 612 | 512 | 501 to 519 | -16% | 68% | 62% | 61 to 62% |
| Presa Vicente Guerrero | 2022-01-31 | 2024-02-05 | 99% | 11,962 | 11,114 | 10,764 to 11,387 | -7% | 56% | 54% | 53 to 54% |
| Lake Itezhi-Tezhi | 2023-11-28 | 2024-12-07 | 81% | 14,318 | 16,762 | 13,600 to 16,782 | +17% | 50% | 54% | 54 to 54% |
| Clanwilliam Dam | 2022-03-26 | 2023-03-31 | 100% | 273 | 260 | 251 to 268 | -5% | 36% | 37% | 36 to 38% |
| Barrage Mohammed V | 2023-07-29 | 2024-07-26 | 100% | 1,373 | 1,562 | 1,551 to 1,579 | +14% | 64% | 79% | 79 to 80% |
| Choke Canyon Reservoir | 2022-03-30 | 2024-04-03 | 100% | 1,704 | 1,543 | 1,493 to 1,594 | -9% | 28% | 25% | 25 to 26% |
| Lake Corpus Christi | 2022-11-30 | 2024-11-24 | 80% | 2,509 | 2,574 | 2,004 to 2,664 | +3% | 38% | 45% | 44 to 46% |

| Summary | |
|---|---|
| Reservoirs measured | 11 of 11 |
| Median absolute error, lost hectares | 13.8% |
| Largest error | 24.2% |
| Median difference in percent lost | 5.1 points |
| JRC value inside our range | 3 of 11 |

## Why two signs of water are used

The plan was MNDWI alone. At Barrage Mohammed V it failed: sunlight was reflected off the lake straight into the satellite. This is called **sun glint**. It makes water bright in shortwave infrared, so 1,300 ha of open water looked like land, and the measured loss was 74% too small.

Every Sentinel-2 image also has a scene classification, a map of clouds, plants, water and more. It still saw the lake. We compared three ways on all reservoirs:

| A pixel is water if | Largest error | Within 25% |
|---|---|---|
| MNDWI says so | 74% | 10 of 11 |
| The scene classification says so | 27% | 10 of 11 |
| **Either says so** | **24%** | **11 of 11** |

This choice was made on the same 11 reservoirs, and mainly one of them decides it. The reason is physical, so we expect it to hold elsewhere.

## Limits

- **The range only covers doubt at the shore line.** It ignores the difference between two images of the same lake on different days, and between two methods. The evidence card must not present it as the full uncertainty. A fixed extra margin is an option, to be set on development reservoirs.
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
