# 0029: The demo website also checks new claims, if the API serves it

Date: 29 December 2026. Status: accepted as part of milestone 6. Extends [ADR 0021](0021-demo-website.md).

## Context

The website only replayed saved checks. A new claim needed the command line, which rules out most people. Milestone 6 asks for a page that someone without satellite knowledge can use.

## Decision

- **One website, two modes.** As plain files it replays saved checks, as before. If the API serves it, the API marks the page, and the page offers a form. There is no second build and no setting.
- **The API serves the built files itself.** It needs no web server and no new dependency.
- **The page asks the API every second** which step a check is at. The step is only kept in the memory of the program that runs the check, because it says nothing about the result.
- **The verdict is shown first, then the map.** The map needs the images again in natural colours, which takes longer than deciding.
- **The map uses images of about 20 m.** The full 10 m took about five times as long. The saved demo checks keep the full sharpness.
- **The measured pixels are saved during the check,** so the coloured area is exactly what was counted. Before, the demo measured everything a second time.
- **An area is marked by moving the map below a fixed frame,** not by drawing. This works with a finger, a mouse and a keyboard alike.
- **Tips are fixed sentences in code,** one for each reason that a user can do something about. No model writes them.

## Consequences

- The API still has no accounts and no limits. It is meant for one's own computer. Opening it to the internet is a separate decision.
- With several API processes, the step is missing if another process answers. The page then only says that the check is running.
- The map and the timeline of a check stay in the cache folder. Since [ADR 0035](0035-share-a-result.md), the pictures are deleted after 90 days.
- The timeline reads the cloud layer of every pass at 160 m. It is only for looking, and no verdict uses it.

## Alternatives

- **A stream of messages from the server** instead of asking every second: more code on both sides, for a check that takes a minute.
- **Drawing a polygon on the map:** more precise, but the program only uses a box, and drawing is hard on a phone.
