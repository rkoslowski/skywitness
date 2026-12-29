# Skywitness claims, version 1

679 short claims in English about burnt land, lakes that lost water and lost forest. Each has a label and can be checked with free satellite images. The task: say `supported`, `contradicted` or `cannot_tell`.

The file is `claims.jsonl`, with one claim per line.

| Split | Claims | What it is |
|---|---|---|
| `development` | 324 | Used to build Skywitness |
| `opened_test` | 315 | Was hidden until one run on 29 December 2026. Skywitness is developed on it now, so later scores of Skywitness on it are not test results. |
| `published` | 40 | Real claims from fact-checks, news and reports, in our own words, with a link |

## Fields

| Field | Meaning |
|---|---|
| `id` | Use it in your answers |
| `set` | `generated` from a reference map, `uncheckable`, or `published` |
| `type` | `wildfire`, `water_loss` or `forest_loss` |
| `text` | The claim. Only this should go into the program that is tested. |
| `label` | The right answer |
| `start`, `end` | The claimed period |
| `claimed`, `unit` | The claimed size, in hectares or percent |
| `event` | Claims about one event are related. Resample by event for an interval. |
| `variant` | How the claim was made, such as `true`, `inflated`, `reduced` or `wrong_date` |
| `burnt_ha`, `map_day`, `bbox` | Only for fires: size, date and box of the official map |

## Score your answers

One line per claim, such as `{"id": "development/wildfire/EMSR719-true", "verdict": "supported"}`. Then, in the main folder:

```
uv run python -m evals.benchmark score answers.jsonl
```

A missing answer counts as `cannot_tell`. Always give the interval too, because many claims are about the same event.

## Results so far

The first version of Skywitness (`0.1.0+09c6291`) on the 315 claims of `opened_test`, while they were still hidden:

| Claims | Metric | Skywitness | Same model from memory | Same model looking at two images |
|---|---|---|---|---|
| Lakes, 55 | Macro F1 | 86% | 21% | 49% |
| Lakes, 55 | Wrong confident | 7% | 29% | 51% |
| Fires, 79 | Macro F1 | 76% | 10% | 52% |
| Fires, 79 | Wrong confident | 3% | 11% | 37% |
| Forest, 141 | Macro F1 | 23% | not run | not run |
| All, 315 | Macro F1 | 54% (46 to 62) | not run | not run |

All details are in the [report](../evals/reports/2026-12-29-frozen-test.md).

## Know this before you use it

- **Generated claims are simple.** They have one place, one period and one size. Real claims are messier.
- **The reference maps are not perfect.** Fire maps often come from sharper commercial images. The lake maps show whole months, and the forest map gives only the year.
- **Forest labels are about size,** measured by counting map pixels. The authors of the map advise against that. Treat these labels as rough.
- **The labels of the 40 published claims were set by one person,** who is not an expert in remote sensing. They rest on what the sources say, not on the images. Nobody has checked them a second time.
- **Places are not included.** Our boxes of lakes and towns come from OpenStreetMap, whose licence does not fit this one.
- **Famous events can be answered from memory.** Test your model without images too.

## Licence and credits

The claims, labels and this page: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Credit "Skywitness claims, version 1" with a link to this repository. The code has its own licence, Apache-2.0.

The claims were made from:

- **Fires:** © European Union, Copernicus Emergency Management Service
- **Lakes:** Source: EC JRC/Google. Pekel et al. 2016, High-resolution mapping of global surface water and its long-term changes, Nature 540, 418-422
- **Forest:** Source: Hansen/UMD/Google/USGS/NASA. Hansen et al. 2013, High-Resolution Global Maps of 21st-Century Forest Cover Change, Science 342, 850-853. CC BY 4.0
- **Published claims:** the linked publishers. Their articles are not part of this file.
