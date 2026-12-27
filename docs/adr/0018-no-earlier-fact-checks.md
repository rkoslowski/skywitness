# 0018: Do not show earlier fact-checks

Date: 28 December 2026. Status: proposed, waiting for the owner.

## Context

The spec wanted earlier fact-checks beside a result, as context that never changes the verdict. The spec also allows cutting this, and lists it as the second thing to cut.

There are two free ways to find them:

- **Google's Fact Check Tools API:** needs a key and an account, and sends every claim to Google.
- **Our own collection:** Set C has 4 fact-checks today. A search over so few finds nothing for nearly every claim.

## Decision

Earlier fact-checks are left out.

## Consequences

- Claims never leave the machine, except for the place name that is looked up.
- Nothing from the web can reach the check, so there is one way less to attack it.
- Users do not learn that somebody has checked the same claim before.

## Bring it back when

The owner accepts an account and that claims are sent to a search service. Then results must be shown apart from the verdict, and a test must prove that the verdict stays the same with and without them.
