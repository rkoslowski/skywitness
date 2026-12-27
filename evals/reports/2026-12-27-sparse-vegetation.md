# A burn index that allows for sparse vegetation

Date: 27 December 2026. Development fires only: 15 fires, each with map dates and claim dates.

**Result:** dividing the fall by the greenness before the fire (**RdNBR**) halves the typical error, from 11% to 6%. More true claims come out right: 13 instead of 10 of 15 with map dates, 11 instead of 8 with claim dates. **It also gives one wrong verdict, where the current method gives none.** Adopted afterwards, see [ADR 0012](../../docs/adr/0012-relative-burn-index.md).

## The idea

The burn index NBR is high for dense green plants and near zero for sparse, dry ones. We call a pixel burnt if NBR falls by 0.27. Sparse ground often cannot fall that far, even if everything on it burns.

A relative index asks how large the fall is **compared with the start**:

| Index | Formula | Source |
|---|---|---|
| dNBR (at the time) | NBR before - NBR after | |
| RBR | dNBR / (NBR before + 1.001) | Parks et al. 2014 |
| RdNBR | dNBR / square root of NBR before | Miller and Thode 2007 |

A fall of 0.2 counts as 0.25 in RdNBR if NBR was 0.64 before, and as 1.0 if it was 0.04.

## Results

Every fire is judged with thresholds chosen **without** it, except in the first two rows, which use the current fixed ones. "dNBR, tuned" shows that better thresholds alone do not help.

| Method | Dates | Median error | Mean error | Largest | Within 25% | EMS in range | True claims right | False areas right | Wrong verdicts |
|---|---|---|---|---|---|---|---|---|---|
| dNBR, now | map | 11.2% | 12.9% | 40% | 13 of 15 | 14 of 15 | 10 of 15 | 27 of 30 | 0 |
| dNBR, now | claim | 11.0% | 19.0% | 77% | 10 of 15 | 13 of 15 | 8 of 15 | 24 of 30 | 0 |
| dNBR, tuned | map | 12.5% | 16.7% | 40% | 12 of 15 | 14 of 15 | 11 of 15 | 27 of 30 | 0 |
| dNBR, tuned | claim | 16.5% | 23.4% | 67% | 11 of 15 | 13 of 15 | 8 of 15 | 24 of 30 | 1 |
| RBR | map | 9.6% | 11.1% | 36% | 13 of 15 | 14 of 15 | 12 of 15 | 28 of 30 | 0 |
| RBR | claim | 7.7% | 15.1% | 51% | 12 of 15 | 13 of 15 | 10 of 15 | 24 of 30 | 0 |
| **RdNBR** | map | **6.1%** | **9.6%** | 35% | 14 of 15 | 14 of 15 | **13 of 15** | 29 of 30 | 0 |
| **RdNBR** | claim | **6.1%** | **10.1%** | 59% | 14 of 15 | 12 of 15 | **11 of 15** | 27 of 30 | **1** |

**The wrong verdict:** the true claim of 180 ha at Biebrza is called exaggerated, because only 73 ha (26 to 130) were measured. Thin cloud hides part of the scar. 82% of the whole area was visible, so our cloud rule did not stop it. The rule should look at the area around the change. That is one of the fixed skeptic checks planned for milestone 4.

## How the thresholds were chosen

The same steps for each index, so that nobody picks a favourite:

1. **Main:** the smallest average error over both date rules.
2. **Low and high:** as close to the main one as possible, while the EMS value stays inside for all but one measurement.

With all 15 fires this gives RdNBR 0.63 (main), 0.81 (low) and 0.39 (high).

## Limits

- **15 fires, mostly dry Mediterranean land.** That is where a relative index should help most. In dense northern forest it may help less. The gain of 3 claims is small and could partly be chance.
- **Three indices were tried,** which makes it a little easier for one to look good by luck.
- **Nearly bare ground** divides by almost zero, so tiny changes can look burnt. The number is limited, but fields remain a risk.
- **The two date rules use the same fires,** so they are not independent tests.

## Repeat it

```
uv run python -m evals.indices    # uses evals/data/areas_dev.json, no network
```

Contains modified Copernicus Sentinel data 2024 and 2025. Fire data: © European Union, Copernicus Emergency Management Service.
