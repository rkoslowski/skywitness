# 0005: Leave tools out until they are needed

Date: 26 December 2026. Status: accepted.

## Context

The brief's default stack includes several services that nothing needs yet. Each one is more to run, secure and explain to people who self-host.

## Decision

| Left out | Used instead | Bring it back when |
|---|---|---|
| PostGIS | Shapes stored as GeoJSON in Postgres | a feature needs to search by location |
| pgvector and reranking | Postgres text search | text search misses relevant fact-checks in an eval |
| Langfuse | A `model_call` table | milestone 4 shows that the table is not enough |
| Foundation models | Spectral indices | an index fails on a claim type and a model does better in an eval |

Self-hosted Langfuse needs ClickHouse, Redis, Postgres and blob storage. Its guide suggests at least 4 cores and 16 GB of memory on one machine.

## Consequences

- Postgres is the only service besides the app and the model server.
- Adding any of these later needs a new ADR with the eval result that justifies it.
