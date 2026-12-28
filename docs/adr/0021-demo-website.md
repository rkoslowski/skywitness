# 0021: How the demo website is built

Date: 28 December 2026. Status: accepted.

## Context

ADR 0008 asks for a static site that replays finished checks. It needs a map, a slider and the evidence card, on a phone and on a desktop.

## Decision

- **React, TypeScript and MapLibre,** as planned in the spec. **Vite** builds them into plain files. Node comes with the dev container.
- **Real checks only.** `web/export.py` runs the real program and saves the evidence card, the two images in natural colours and the measured pixels. The website adds no numbers of its own.
- **Two maps on top of each other** make the slider. The upper one is cut off at the divider.
- **Two colours carry meaning:** yellow is what was claimed, magenta is what we measured. The claimed size is also drawn as a ring with exactly that area.
- **The background map comes from OpenFreeMap.** It is free and needs no key.

## Consequences

- An example is run with a script, so nobody confirms its place. The script prints the place, and a person must look at it. In a first run, "Novo Progresso, Brazil" was a city district and not the town in the Amazon.
- The ring has the claimed area, not the claimed shape. Its middle is the middle of what we measured.
- For lakes, the coloured pixels are water that is gone. The measured number also counts new water, so it can be a little smaller.
- Visitors contact OpenFreeMap. Without it, the images still show on an empty background.
- Each example adds up to about 4 MB to the repository.
