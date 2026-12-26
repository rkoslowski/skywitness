# 0002: Code decides the verdict

Date: 26 December 2026. Status: accepted.

## Context

The brief lets the LLM choose tools and explain results, while code measures. It leaves open who decides the verdict. An LLM that decides can be swayed by its memory of an event, by text hidden in a claim, or by chance.

## Decision

A tested function decides, by comparing the claimed value with the measured range. The LLM has three jobs:

1. turn the claim into typed fields
2. choose at most one extra measurement from a fixed list
3. word the explanation

Every number in the explanation is checked against the evidence. If one does not match, a fixed template is used.

## Consequences

- The same input gives the same verdict, and every rule can be tested.
- A small local model is enough, because it cannot invent a result.
- A misread claim still leads to a wrong verdict. Parsing gets its own eval, and the user confirms the place and dates.
- Claims that do not fit the rules return `cannot_tell`.

## Alternatives

- **The LLM decides from the evidence:** more flexible with unusual claims, but harder to test and to defend. The vision baseline shows how well this works.
