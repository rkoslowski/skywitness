# 0026: Follow a fire that reaches the edge, once, up to 20 km

Date: 29 December 2026. Status: built, waiting for the owner's OK on the new limit of 20 km.

## Context

A fire is searched up to 10 km around the named place. If it reaches the edge of that window, we only measure a part of it, and most claims stay open (`cut_off`). This was the most common reason for a missing verdict on fires in the [frozen test](../../evals/reports/2026-12-29-frozen-test.md): 11 of 25.

## Decision

- **If the measured fire touches the edge, the search is widened once, to 20 km around the place.**
- **The same fire is measured again,** not the largest one in the wider window. It must share a cell of 200 m with the patch from the first search.
- The images are chosen again for the wider window, starting from the days that were used first.
- **The first result stays** if there is no clear image of the wider window, or if less than 80% of it can be seen.
- If the fire touches the edge of the wider window too, the old rule applies: its area is only a lower limit.

The new limit is 20 km. It is twice the first one, and was not tuned: no other value was tried.

## Result

On fires that reached the edge, with the opened test claims ([ADR 0025](0025-opened-test-set.md)). These are development scores, not test results.

| 79 opened fire claims | Before | After |
|---|---|---|
| Right | 52 | 58 |
| Wrong and confident | 2 | 2 |
| No verdict | 25 | 19 |
| Macro F1 | 76% | 82% |

| Fire | Official map | Before | After |
|---|---|---|---|
| EMSR746 | 10,000 ha | 5,594 ha | 9,719 ha |
| EMSR767 | 5,800 ha | 5,150 ha | 5,496 ha |
| EMSR811 | 10,000 ha | 7,862 ha | 7,974 ha |

No verdict got worse. The 62 development claims did not change. The official size is rounded as in the claim.

## Consequences

- A check of a very large fire takes about twice as long, because it reads four times the area.
- One fire (EMSR747) still reaches the edge, because clouds hide the wider area.
- A wider window can join two fires that burned close to each other in the same weeks.

## Alternatives

- **Always search 20 km:** slower for every fire, and more chances to pick up a different, larger fire.
- **Keep widening until the fire ends:** no upper limit on time and data.
- **Fill cloud gaps with other days,** which would help the many claims lost to clouds. We tried it, and dropped it. On 72 fire claims, the right verdicts fell from 56 to 38. On 48 lake claims, they fell from 44 to 35, with 4 new confident mistakes. Different days have different light and dryness, and that looks like change.
