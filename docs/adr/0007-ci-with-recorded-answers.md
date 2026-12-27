# 0007: CI uses recorded model answers

Date: 26 December 2026. Status: accepted. Changed on 27 December 2026, see the end.

## Context

Each pull request should run a small eval. GitHub's runners are too slow for the local model, and an API key in CI costs money and is risky with outside contributions.

## Decision

- CI uses small image windows stored in the repo and recorded model answers.
- Each recording is stored with a hash of the prompt, model name and settings. If they change without new recordings, CI fails.
- A regression against the stored result blocks the merge.
- Full evals run by hand on the laptop.

## Consequences

- CI is free, repeatable and needs no key.
- It tests our code, not the model. Only a full run shows whether a new prompt is better.
- Image windows must stay small, a few megabytes in total.

## Change: checksums instead of images

The images for the vision baseline are not in the repo. `evals/data/images_dev.json` holds their scene IDs and checksums, and the checksum is part of the hash of each recording. A changed image still fails CI, all claims can be replayed instead of a few, and the repo stays small. The images can be made again with `python -m evals.images`. Code that reads images is tested separately, on the stored windows in `tests/windows`.
