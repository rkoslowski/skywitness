# 0025: The opened test set is for development now

Date: 29 December 2026. Status: accepted by the owner.

## Context

The frozen test set was run once, see the [report](../../evals/reports/2026-12-29-frozen-test.md). We have seen its results claim by claim, so it can never give a fair number again.

It also shows mistakes that the development claims do not:

| Problem | Development claims | Opened test claims |
|---|---|---|
| Fire at the edge of the searched area | 0 | 11 |
| Confident and wrong | 2 | 18 |

## Decision

- **The 315 opened claims may be used for development,** like the other development claims.
- **The result of 29 December 2026 stays the official one** for version `0.1.0+09c6291`. It is never replaced by a later run on the same claims.
- **A new version gets a new number only from a new frozen test** with events that are in neither set. Its plan is published before the run, as last time.
- **Until then, every score on these 315 claims is called a development score,** wherever it is shown.

## Consequences

- There are about twice as many development claims, with the hard cases in them.
- New events must be found for the next test. Few fires have a public map, so this can take a while.
- The files keep their names and checksums, because the recorded result depends on them.

## Alternatives

- **Leave the opened claims unused:** cleaner to explain, but the two problems above could not be studied before new events are collected.
- **Run the improved version on the same claims and call it a test:** not honest. We would have fixed exactly the mistakes that we had seen.
