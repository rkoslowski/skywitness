# 0020: Do not test a foundation model before the release

Date: 28 December 2026. Status: accepted by the owner.

## Context

[ADR 0005](0005-leave-out-until-needed.md) allows a foundation model, a large network trained on many satellite images, once an index fails on a claim type. Forest comes close: we find about a third of the clearings in the Amazon that Brazil's space agency maps, and cannot confirm an exact size, see [ADR 0015](0015-forest-claims.md).

A test needs a new dependency and a large download. The machine has no dedicated GPU.

## Decision

No test before the release. Forest claims now say what is certain, that forest was lost, and show the range.

## Bring it back when

Users need forest sizes, and a small test on the development places shows a better match with PRODES than our index. Fires and lakes do not need it.
