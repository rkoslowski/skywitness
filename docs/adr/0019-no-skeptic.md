# 0019: Leave out the skeptic

Date: 28 December 2026. Status: proposed, waiting for the owner. The code already follows it, because the skeptic was only built as an eval.

## Context

The spec wanted a step that looks for other explanations and may ask for one more measurement. A model would choose it from a fixed list. The spec also says that it stays only if it helps.

We compared 95 development claims with and without it, see the [report](../../evals/reports/2026-12-28-skeptic.md). With the model choosing, no verdict changed.

## Decision

There is no skeptic step in the product. The fixed checks from the spec for season and harvest were not built one by one. Their common idea, comparing with the year before, was tested and spoiled 17 right verdicts.

## Alternatives

- **A fixed rule: if the verdict is open, also try a newer image.** It settled 8 of the 12 open claims correctly and one wrongly. That raises wrong confident verdicts from 0% to 1.1%.
- **The same with an older image or a wider area.** Each settled 4 and got none wrong. With so few claims this may be luck, and each costs one more image search per open claim.

## Consequences

- A check stays at two model calls, with no extra image search.
- About 13% of these claims stay at `cannot_tell`, although a second image could settle some of them.

## Bring it back when

There are wrong confident verdicts that a second look could catch, or the owner prefers fewer open answers over a small risk. A fixed rule should be tried first, on new development events.
