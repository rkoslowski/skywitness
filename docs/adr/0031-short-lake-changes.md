# 0031: Judge a short lake change by images from inside its period

Date: 29 December 2026. Status: built, waiting for the owner's OK on the two limits.

## Context

A lake was always compared with the same day a year or more earlier, because lakes rise and fall with the seasons. That is right for "has shrunk since 2020". It is wrong for "lost 480 hectares between May and November 2023": that claim is about these months, and a comparison with November 2022 answers another question.

## Decision

- **If a claim says that the change happened within a time of less than 330 days,** the first clear image after its start is compared with the last clear image before its end. Words such as "between May and November" or "within three weeks" say so. "In August 2023" does not, and is still compared with a year earlier.
- **The two images must be at least half of the period apart.** Otherwise the result is `cannot_tell` with `cloud_cover`.
- **The upper bound grows with the part of the period that has no image,** because more of the loss may have happened there.
- The evidence card says that the lake was not compared with a normal year.
- There is no second look with a newer image, because that one would lie outside the period.

The limits of 330 days and one half were chosen before the test and not tuned.

## Result

For 24 lakes we took the two months of one year with the largest loss in the JRC water data, and wrote three claims about each: the true loss, 3 times as much, and a third of it.

| 72 claims | A year earlier (before) | Inside the period (now) |
|---|---|---|
| Median error of the size | 35% | 15% |
| True claims: right / wrong / no verdict | 8 / 9 / 7 | 10 / 1 / 13 |
| 3 times the size | 20 / 0 / 4 | 14 / 0 / 10 |
| A third of the size | 16 / 1 / 7 | 19 / 1 / 4 |
| **All** | **44 / 10 / 18** | **43 / 2 / 27** |

**The gain is fewer mistakes, not more right answers.** Six of the 24 lakes stay partly open because water is gone at the edge of the wider box too ([ADR 0034](0034-follow-a-lake.md)). For four of them the measured loss was within 10% of the reference, so this limit may be too careful for short changes. The "before" column was measured without that limit.

Of the 97 lake claims that we develop with, none is worded like this. So this rule does not change any recorded score.

## Consequences

- "The lake lost 500 hectares between May and October" can now be `supported`, although it may lose as much every summer. The card says this.
- The reference counts whole months and we compare two days, so a part of the error is not ours.

## Alternatives

- **Compare with the same months of the year before too,** and say whether the loss is unusual: useful, but it is another question than the claim. An idea for later.
