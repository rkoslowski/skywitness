# 0033: No radar as a backup for cloudy lakes

Date: 29 December 2026. Status: tested and left out, waiting for the owner's OK.

## Context

Radar satellites see through clouds. Water is smooth, sends little of the radar signal back, and looks dark. So radar could step in when clouds hide a lake. This was planned for milestone 7.

## Test

11 lakes with a known loss, Sentinel-1 images, up to 4 passes averaged before and after. "Water" is every pixel darker than a threshold:

| Threshold | Median error | Within 25% | Off by a third or more |
|---|---|---|---|
| -17 dB | 39% | 5 of 11 | 6 |
| -16 dB | 25% | 6 of 11 | 4 |
| -15 dB | 19% | 7 of 11 | 3 |
| -14 dB | 23% | 6 of 11 | 5 |

With the optical images we use now, the lost area has a median error of 13% ([ADR 0027](0027-water-without-mud.md)).

## Decision

**Radar is not used.** Even the best threshold, picked with the answers in view, is far off for 3 of 11 lakes. Wind makes water rough and bright, and dry sand is as dark as water. So the right threshold changes from lake to lake.

It would also help very few claims: of 97 lake claims in development and the opened test, clouds stop only one.

## Alternatives

- **A threshold for each lake,** found from its own image: a known method, and the best way back if clouds become a real problem, for example in the tropics.
- **A longer search for a clear image:** the lake can change in the meantime.
