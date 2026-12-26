# 0003: LangGraph for the workflow

Date: 26 December 2026. Status: accepted.

## Context

The workflow is a mostly straight sequence. It pauses once for the user and can measure again once.

## Decision

Use LangGraph (version 1.3.6 at the time, MIT licence) for typed state, saved progress and the confirmation pause. The owner chose it knowing the case against it, partly because the skill is worth showing.

Only `graph.py` may import LangGraph. Measuring and deciding are plain functions.

## Consequences

- Pausing, and continuing after a restart, are built in.
- It adds a large dependency with its own conventions and frequent releases. Pin the version.
- Because the steps are plain functions, removing it later means rewriting one file.

## The case against it

Plain Python functions and one database row for the state would be enough. That would be less code to learn and easier to debug. If LangGraph gets in the way twice, reconsider.
