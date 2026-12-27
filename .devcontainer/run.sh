#!/bin/sh
# Run a command in the dev container without an editor, e.g. .devcontainer/run.sh uv run pytest
set -eu
repo=$(cd "$(dirname "$0")/.." && pwd)
cache=${SKYWITNESS_CACHE:-$HOME/.cache/skywitness}
mkdir -p "$cache"
podman build -q -t skywitness-dev -f "$repo/.devcontainer/Containerfile" "$repo/.devcontainer" >/dev/null
env_file=
if [ -f "$repo/.env" ]; then env_file="--env-file=$repo/.env"; fi
if [ -t 0 ]; then tty=-it; else tty=; fi
# pasta -T lets the container reach only the model server and the database on this machine.
# SKYWITNESS_PUBLISH=8000 publishes the API, on this machine only.
# shellcheck disable=SC2086  # empty options must vanish
exec podman run --rm $tty $env_file ${SKYWITNESS_PUBLISH:+-p "127.0.0.1:$SKYWITNESS_PUBLISH:8000"} \
    --network=pasta:-T,8089,-T,5433 --userns=keep-id --security-opt=label=disable \
    -v "$repo:/workspaces/skywitness" -v "$cache:/home/dev/.cache/skywitness" -v skywitness-uv-cache:/home/dev/.cache/uv \
    -e SKYWITNESS_HOST_CACHE="$cache" -w /workspaces/skywitness skywitness-dev "$@"
