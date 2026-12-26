# 0001: Imagery source and the offset rule

Date: 26 December 2026. Status: accepted.

## Context

Since January 2022, original Sentinel-2 files store every value 1,000 too high. Getting this wrong creates fake change. Earth Search offers two Sentinel-2 collections that handle it differently.

Items in `sentinel-2-l2a` have a flag, `earthsearch:boa_offset_applied`, and a listed offset, usually `-0.1`. The brief said to follow them. **They cannot be trusted:**

- Items flagged `True` still list `-0.1`, although the pixels are already corrected.
- About 1.17 million items after 26 January 2022 are flagged `False`. Their pixels are corrected too.

We compared the red band of 15 `sentinel-2-l2a` items with uncorrected copies of the same scene, 10 flagged `False` and 5 flagged `True`. All 15 were lower by about 1,000, so all were already corrected.

| Flag | Items compared |
|---|---|
| `False` | S2B_30TVL_20221117_0, S2B_30SVF_20221114_0, S2B_30STF_20221114_0, S2A_11SNU_20221114_0, S2C_11SPD_20241130_1, S2B_54HVK_20250311_0, S2C_31SEA_20241129_1, S2C_31SDA_20241219_1, S2A_30SUG_20230322_0, S2B_29SQC_20220531_0 |
| `True` | S2B_31TBF_20250628_0, S2A_31TBF_20250715_0, S2C_29TNE_20260806_0, S2B_29TNE_20210807_1, S2B_29TNE_20220802_0 |

Uncorrected copies came from `sentinel-2-c1-l2a`, or from Planetary Computer for 2022.

## Decision

- Use `sentinel-2-l2a` as the main source.
- For `sentinel-2-l2a`, ignore the flag and the listed offset. Reflectance is the stored value divided by 10,000.
- For `sentinel-2-c1-l2a`, subtract 1,000 first.
- Keep one item per tile and satellite pass.

## Consequences

- The rule rests on a sample, not on documentation. A test compares both collections, and measurements record which rule was used.
- Earth Search could change its files. If the test fails, stop and investigate.

## Alternatives

- **Collection 1 as the main source:** consistent, but most of 2022 is missing.
- **Copernicus Data Space:** the official source, but it needs an account and its files are slower to read in small windows. Kept as a fallback.
