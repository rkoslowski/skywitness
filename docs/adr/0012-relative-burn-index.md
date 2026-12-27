# 0012: Relative burn index

Date: 27 December 2026. Status: **proposed**.

## Context

We call a pixel burnt if the burn index falls by 0.27 or more. In sparse, dry vegetation the index starts low and cannot fall that far, so these fires are measured 14 to 40% too small. On development fires this is the main reason why true claims get `cannot_tell`.

## Decision

Divide the fall by the square root of the index before the fire (RdNBR). Thresholds: 0.63 for the estimate, 0.81 for the low bound and 0.39 for the high bound.

## Consequences

- The typical error on 15 development fires falls from 11% to 6%, each fire judged with thresholds chosen without it. See the [report](../../evals/reports/2026-12-27-sparse-vegetation.md).
- One true claim gets a wrong verdict, because thin cloud hides part of the scar. This needs a check of the area around the change.
- In the whole pipeline, with a wide window, it is the other way round: the index in use gives one wrong verdict in 62 claims and RdNBR none. The thresholds were set on the same fires. See the [report](../../evals/reports/2026-12-27-pipeline.md).
- The index is one step harder to explain than a plain difference.
- The thresholds rest on 15 fires, mostly in Greece and Spain.

## Alternatives

- **Keep dNBR:** simpler, and no wrong verdict so far. But 7 of 15 true claims with claim dates stay undecided.
- **Tune the dNBR threshold:** did not help on fires left out of the tuning.
- **RBR:** no wrong verdict, but a smaller gain.
