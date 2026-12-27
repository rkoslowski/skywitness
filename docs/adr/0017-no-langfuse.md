# 0017: Do not add Langfuse

Date: 28 December 2026. Status: proposed, waiting for the owner.

## Context

[ADR 0005](0005-leave-out-until-needed.md) said to bring Langfuse in if a plain record of the model calls is not enough. It is a tool that stores and shows what a program asked a model.

A check makes two model calls: one to read the claim and one to word a sentence. Each is saved with the check, with the model name, the full answer, the time and the token counts. The evals keep every answer in a file.

This was enough for everything in milestones 1 to 4. The 22 attacks that worked were found and understood from the recorded answers alone.

## Decision

Langfuse is not added. The calls stay in the saved state of each check. The separate `model_call` table from the spec is not built either, because nothing needs to search across checks.

## Consequences

- Self-hosting stays at one database, the app and the model server. Langfuse alone needs ClickHouse, Redis, Postgres and file storage.
- There is no page to browse the calls. Whoever wants to see them reads the database or the JSON output.

## Bring it back when

- a check makes many calls that depend on each other, or
- several people run Skywitness and somebody has to compare their model calls.
