# 0012: Relative burn index

Date: 27 December 2026. Status: accepted by the owner.

## Context

We called a pixel burnt if the burn index fell by 0.27 or more (dNBR). In sparse, dry vegetation the index starts low and cannot fall that far, so these fires were measured 14 to 40% too small. In the whole pipeline this gave one wrong confident verdict: a true claim of 980 ha was called exaggerated.

## Decision

Divide the fall by the square root of the index before the fire (RdNBR). Thresholds: 0.63 for the estimate, 0.81 for the low bound and 0.39 for the high bound.

## Consequences

- The typical error on 15 development fires falls from 11% to 6%, each fire judged with thresholds chosen without it. See the [report](../../evals/reports/2026-12-27-sparse-vegetation.md).
- In the whole pipeline, the wrong verdict becomes `cannot_tell`, and 45 instead of 43 of 62 claims are right. These thresholds were set on the same fires, so expect less elsewhere. See the [report](../../evals/reports/2026-12-27-pipeline.md).
- Thin cloud over a scar can still hide part of it. In a tight box around the Biebrza fire this gave a wrong verdict. A check of the area around the change is planned for milestone 4.
- Dense, green vegetation must now change more before it counts as burnt. A light burn in a forest can be missed. Few of the 15 fires test this, because they are mostly in Greece and Spain.
- The index is one step harder to explain than a plain difference.
- dNBR stays in the code to compare with. Going back is one line in `wildfire.py`, plus recording the explanations again.

## Alternatives

- **Keep dNBR:** simpler. But 7 of 15 true claims with claim dates stay undecided, and one gets a wrong verdict in the whole pipeline.
- **Tune the dNBR threshold:** did not help on fires left out of the tuning.
- **RBR:** no wrong verdict, but a smaller gain.
