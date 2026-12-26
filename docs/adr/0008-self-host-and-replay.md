# 0008: Self-hosting and a static replay demo

Date: 26 December 2026. Status: accepted.

## Context

A public site that checks any claim costs money per visitor and needs protection against abuse. Recruiters still need something to click.

## Decision

- Publish the code so that anyone can self-host it with Podman Quadlets.
- Publish a static demo that replays finished verdicts, with saved images and results. It makes no model calls and needs no server.
- The demo says clearly that it replays saved runs.

## Consequences

- No running costs, and the demo can stay online for years.
- Visitors cannot check their own claims without self-hosting.
- The web interface must work from saved files as well as from the live API.
- A live site stays possible later. It would need daily limits and a budget.
