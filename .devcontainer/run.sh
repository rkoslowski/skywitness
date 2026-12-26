#!/bin/sh
# Run a command in the dev container without an editor, e.g. .devcontainer/run.sh uv run pytest
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
podman build -q -t skywitness-dev -f "$repo/.devcontainer/Containerfile" "$repo/.devcontainer" >/dev/null
exec podman run --rm --userns=keep-id --security-opt=label=disable \
    -v "$repo:/workspaces/skywitness" -v skywitness-uv-cache:/home/dev/.cache/uv \
    -w /workspaces/skywitness skywitness-dev "$@"
