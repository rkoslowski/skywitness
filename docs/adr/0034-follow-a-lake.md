# 0034: Follow a lake beyond its outline on the map

Date: 29 December 2026. Status: built, waiting for the owner's OK.

## Context

A lake is searched in the box around its outline in OpenStreetMap, plus 500 m. The outline shows the lake of today. With Landsat, claims reach back to 1985, when some lakes were much longer.

Elephant Butte Lake in the USA showed the problem. Its northern part was water in 1995 and is not on today's map. The claim "lost 8,000 hectares between 1995 and 2004" was `contradicted`, because we saw only 4,300 hectares of loss inside the box.

## Decision

- **If water is gone at the edge of the box over 200 m or more, the lake is searched again in a box of 10 km around the outline.** It is the same idea as for fires: not the lake but the change has to reach the edge.
- In the wider box only this lake is measured, not its neighbours.
- **If water is gone at the new edge too, or clouds hide the wider box, we know only a part of the lake.** Then a loss in hectares is a lower limit: it can show that a claim is too small, never that it is too large. A loss in percent cannot be judged at all. The result is `cannot_tell` with `cut_off`, as for fires. The only exception is "has dried up", because water that is still there disproves it.
- A box that the user marked by hand is taken as it is.

The limits of 200 m and 10 km were set once and not tuned.

## Result

Elephant Butte Lake now ends as `cannot_tell` (`cut_off`), with a loss of at least 4,600 hectares, because it reaches even further north than 10 km.

97 claims about 25 lakes, all of them used for development. Right / wrong and confident / no verdict:

| | Before | Now |
|---|---|---|
| Claims we build with (42) | 39 / 0 / 3 | 38 / 0 / 4 |
| Opened test claims (55) | 45 / 1 / 9 | 41 / 1 / 13 |

**The rule costs right verdicts and catches no mistake in these sets.** Five verdicts changed, all from right to `cannot_tell`:

- Lago Pozzillo, 2 claims: followed further out, the measured loss grew from 57 to 69 hectares. The reference says 45.
- Nagarjuna Sagar, 1 claim: water is gone at the edge, so only a lower limit is known.
- Elephant Butte Lake and Medina Lake, 1 claim each: clouds hide too much of the lake itself. This comes from judging what is visible at the lake instead of in the whole box.

We propose to keep it, because the mistake it prevents is a confident wrong verdict about old claims, and these sets hold no claims from before 2020.

## Consequences

- If a lake is full at the edge of the box but shrank further out, we do not notice it.
- Four images are read instead of two for such lakes.

## Alternatives

- **Follow every lake whose water reaches the edge:** tried first. Three reservoirs on wide rivers then stayed open although nothing had changed at the edge, and five right verdicts were lost.
