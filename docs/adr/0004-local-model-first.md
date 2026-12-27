# 0004: Local model first, API optional

Date: 26 December 2026. Status: accepted. German was dropped from version 1 by [ADR 0010](0010-english-first.md).

## Context

This is a portfolio project, and the owner wants to start without spending money. The laptop has a Ryzen 7 PRO 8840U, 29 GB of memory and only integrated graphics.

## Decision

- Run an open model of about 4 to 8 billion parameters on a local llama.cpp server.
- Put all model calls behind one small interface, so that an API model is one setting away.
- Choose the model in milestone 1 by testing speed and parsing, in English and German.
- The API spending limit is 0 unless the owner sets one.

## Consequences

- Developing, testing and self-hosting can be free.
- It will be slower. Full evals probably run overnight, and the 90-second goal may be missed.
- Small models may misread more claims, especially in German. This is measured before anything depends on it.
- The vision baseline is a weak opponent. Reports must say so.

## When to reconsider

If the chosen model misses the parsing goal, compare it with an API model on the same claims. Ask before spending money.
