#!/bin/sh
# Run a command in the dev container without an editor, e.g. .devcontainer/run.sh uv run pytest
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
cache=${SKYWITNESS_CACHE:-$HOME/.cache/skywitness}
mkdir -p "$cache"
podman build -q -t skywitness-dev -f "$repo/.devcontainer/Containerfile" "$repo/.devcontainer" >/dev/null
# pasta -T lets the container reach only the model server port on this machine.
exec podman run --rm --network=pasta:-T,8089 --userns=keep-id --security-opt=label=disable \
    -v "$repo:/workspaces/skywitness" -v "$cache:/home/dev/.cache/skywitness" -v skywitness-uv-cache:/home/dev/.cache/uv \
    -w /workspaces/skywitness skywitness-dev "$@"
