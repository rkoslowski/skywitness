# 0010: English first

Date: 27 December 2026. Status: accepted.

## Context

The specification asked for claims in English and German. That doubles the parsing tests, adds German claims to every eval set, and needs separate results per language. The project is aimed at an English-speaking audience.

## Decision

Version 1 accepts claims in English only. A claim in German gets a clear message that it is not supported yet, and no verdict.

## Consequences

- Set A keeps its size, so the quarter that was planned as German becomes English. Results per claim type get a little more certain.
- Place names stay international: "Paüls" and "Jüterbog" must still work.
- German number reading and language detection already exist and are tested. They stay, because spotting German is needed for the message.
- German results from the milestone 1 model test are kept as a record. They do not influence the choice of model.

## When to reconsider

When the English version works from start to finish, and someone wants to check German claims.
