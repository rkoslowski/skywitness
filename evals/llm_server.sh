#!/bin/sh
# Serve one local model for evals, reachable only from this machine.
# Usage: evals/llm_server.sh MODEL.gguf [cpu|vulkan]    Stop: podman stop skywitness-llm
set -eu
models=${SKYWITNESS_MODELS:-$HOME/.local/share/skywitness/models}
case ${2:-vulkan} in
    cpu) image=server@sha256:39d531ef01cf30b251ab62fcab590bd8476e8a47f03f371ac6b0830859759365; gpu= ;;
    vulkan) image=server-vulkan@sha256:8782c601cda7aab130d18386fd8b73ac43f423be0ea3f62a24920637c3e01d1d; gpu="--device /dev/dri --group-add keep-groups" ;;
    *) echo "second argument must be cpu or vulkan" >&2; exit 2 ;;
esac
# shellcheck disable=SC2086  # $gpu holds several options
exec podman run -d --rm --name skywitness-llm --security-opt=label=disable $gpu \
    -v "$models:/models:ro" -p 127.0.0.1:8089:8089 "ghcr.io/ggml-org/llama.cpp:$image" \
    -m "/models/$1" --host 0.0.0.0 --port 8089 -c 4096 -np 1 -t 8 -ngl 99 --reasoning-budget 0
