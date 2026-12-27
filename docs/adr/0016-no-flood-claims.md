# 0016: Do not check flood claims

Date: 27 December 2026. Status: proposed, waiting for the owner. The code already follows it.

## Context

The spec allows flood claims to be cut if they do not work. We tested free Sentinel-1 radar images on 28 development floods, see the [report](../../evals/reports/2026-12-27-floods.md):

- 7 of 28 floods had no usable image before the last official map. Only 13 had one within two days.
- On the very same image, our size was within 25% of the official one for at most 4 of 14 maps, and almost always too small.
- The images need an anonymous token, and the metadata says that an account is required. So access may end.

## Decision

Flood claims are declined with `type_not_supported` and a sentence that says why.

## Consequences

- Skywitness has three claim types: fires, lakes and forest.
- There is no radar code in the product. The study stays in `evals/`, so that it can be repeated.
- The test set has no floods.

## Alternatives

- **Check only whether there was a flood,** without a size. The result would always be `partly_checked`. It is honest and possible, but only for about half of the floods, and it adds a new data source. This is the best way back if floods matter.
- **Support "more than X hectares" only:** right, but a user would wonder why the opposite is never refuted.
- **Commercial radar images:** they cost money.
- **Show the Copernicus EMS map as context:** covers only mapped events, and is somebody else's measurement.
