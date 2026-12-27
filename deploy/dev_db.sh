#!/bin/sh
# Start Postgres for development, reachable only from this machine on port 5433.
# Needs POSTGRES_PASSWORD in .env. The data stays in the volume skywitness-db.
# Stop: podman stop skywitness-db
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
if ! grep -q '^POSTGRES_PASSWORD=.' "$repo/.env"; then
    echo "Copy .env.example to .env and set POSTGRES_PASSWORD first" >&2
    exit 2
fi
exec podman run -d --rm --name skywitness-db -p 127.0.0.1:5433:5432 \
    --env-file "$repo/.env" -e POSTGRES_USER=skywitness \
    -v skywitness-db:/var/lib/postgresql docker.io/library/postgres:18-alpine
