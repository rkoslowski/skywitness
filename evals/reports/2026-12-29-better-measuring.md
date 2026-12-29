# Better measuring: fires, lakes and forest

Date: 29 December 2026. Local model Gemma 4 E4B, 4-bit.

**In short:** confident mistakes on the 275 opened claims fell from 15 to 3. The price is 11 right answers less, because the program now says more often that it cannot tell.

**These are development scores.** The opened claims were a test once, and we have looked at them since ([ADR 0025](../../docs/adr/0025-opened-test-set.md)). The official result stays the one in the [frozen test](2026-12-29-frozen-test.md). A new test needs new events, see the [plan](2026-12-29-second-test-plan.md).

## Before and after

Right / wrong and confident / no verdict.

| Claims | Number | Before | After | Macro F1 |
|---|---|---|---|---|
| Fires, development | 62 | 50 / 0 / 12 | 50 / 0 / 12 | 87% to 87% |
| Lakes, development | 42 | 38 / 0 / 4 | 39 / 0 / 3 | 93% to 96% |
| Forest, development | 180 | 18 / 0 / 134 | 14 / 0 / 138 | 13% to 9% |
| Fires, opened test | 79 | 52 / 2 / 25 | **58** / 2 / 19 | 76% to **82%** |
| Lakes, opened test | 55 | 48 / 4 / 3 | 45 / **1** / 9 | 86% to 87% |
| Forest, opened test | 141 | 24 / 9 / 86 | 10 / **0** / 109 | 23% to 8% |
| **All, opened test** | 275 | 124 / 15 / 114 | 113 / **3** / 137 | 43% to 42% |

"No verdict" counts claims that could be checked. The rest of the forest claims should get `cannot_tell`, and did not.

## What changed

| | Change | Decision |
|---|---|---|
| Fires | A fire that reaches the edge of the searched area is followed further out, once | [ADR 0026](../../docs/adr/0026-wider-fire-search.md) |
| Lakes | Water is told from mud with near-infrared light | [ADR 0027](../../docs/adr/0027-water-without-mud.md) |
| Forest | We only say whether forest was lost, never whether the size is right | [ADR 0028](../../docs/adr/0028-forest-lost-or-not.md) |

## What got worse

- **Lakes:** 8 opened claims about Nagarjuna Sagar, Lake Travis, Hartbeespoort Dam and O. C. Fisher Lake have no verdict any more. Six of the old verdicts were right, two were wrong.
- **Forest scores:** the labels of these claims are about sizes. We do not judge sizes any more, so nearly every answer counts as a miss. The labels stay, so that nothing looks better than it is.
- **Forest claims that exaggerate** are not caught any more, even if they name ten times the real loss.

## What is still wrong

| Claim | Said | Should be | Why |
|---|---|---|---|
| Hartbeespoort Dam, true claim | contradicted | supported | Floating plants cover the water |
| Two claims about fires | confident and wrong | | See the [frozen test](2026-12-29-frozen-test.md) |

## Tried and dropped

**Filling cloud gaps with images from other days.** On 72 fire claims, right verdicts fell from 56 to 38. On 48 lake claims they fell from 44 to 35, with 4 new confident mistakes.

## Repeat it

```
uv run python -m evals.pipeline      # development events, one by one
uv run python -m evals.final expect  # all development scores with intervals
```

The opened test claims were measured again with a script that is not part of the repository.
