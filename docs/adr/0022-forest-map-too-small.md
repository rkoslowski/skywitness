# 0022: Never contradict a claim about more forest than the map shows

Date: 28 December 2026. Status: accepted by the owner. Replaced by [ADR 0028](0028-forest-lost-or-not.md).

## Context

Only what the Hansen map of the year 2000 shows as forest is measured, see [ADR 0015](0015-forest-claims.md). In the [run on real claims](../../evals/reports/2026-12-28-set-c.md), two claims were contradicted with "no change", although the map holds less forest than they are about:

| Place | Claimed | Forest on the map |
|---|---|---|
| Phnom Tamao, Cambodia | 500 ha | 335 ha |
| Kancha Gachibowli, India | 162 ha | 10 ha |

Forest that grew after 2000 is not on the map, so its loss is never measured.

## Decision

If the claimed size is larger than all the mapped forest in the searched area, the claim is never `contradicted`. The result is `cannot_tell` with `more_than_forest_map`, and the text says that newer forest is missing. A loss that was measured still counts.

There is no new threshold. The rule follows from what the map can show.

## Consequences

- **Some gross exaggeration passes.** Of 74 true development claims made ten times larger, 66% are contradicted instead of 68%. Up to five times, nothing changes. No recorded score changes.
- **The development set does not test the rule.** Its forest claims were made from the same map, so they are always about mapped forest. Only the unit tests and the two claims above do.
- **The rule was written after we had seen the mistake.** So the first result on the real claims stays the official one.

**Still open:** if the claim is a little smaller than the mapped forest, or gives no size, young forest can still lead to a wrong `contradicted`.

## Alternatives

- **A newer forest map:** would solve the cause, but it is a new data source and all forest thresholds would need a new check.
- **Never contradict a forest claim:** safe, but then no exaggeration is ever found.
