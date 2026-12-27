# 0011: Gemma 4 E4B as the local model

Date: 27 December 2026. Status: accepted.

## Context

[ADR 0004](0004-local-model-first.md) asked for a test of open models before anything depends on one. Three were tested on reading claims. The [report](../../evals/reports/2026-12-27-parsing.md) has the details.

## Decision

Use Gemma 4 E4B, 4-bit (`gemma-4-E4B-it-Q4_0.gguf`), on llama.cpp with the integrated graphics.

On 24 new English claims it got every field right in 21, against 17 for Qwen3-VL 4B. It also ignored both hidden instructions, while Qwen obeyed one.

## Consequences

- Reading a claim takes about 4 seconds, 1.5 times as long as Qwen. That leaves most of the 90-second goal for images.
- The lead is not statistically proven. The answers are stored, so the choice can be checked again with more claims.
- Code, not the model, supplies numbers, units, the language and the default "about".
- The model can also read images, which the vision baseline needs. It does this badly, see the [baseline report](../../evals/reports/2026-12-27-baselines.md). Code measures anyway.

## Alternatives

- **Qwen3-VL 4B:** faster and half the size, but it turned plain numbers into "less than" and missed an attack. It is the fallback if speed becomes the problem.
- **Ministral 3 8B:** slowest, and it often left out the end date.
- **An API model:** not needed for reading claims so far, and it costs money.
