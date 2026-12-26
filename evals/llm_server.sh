#!/bin/sh
# Serve one local model for evals, reachable only from this machine.
# Usage: evals/llm_server.sh MODEL.gguf [cpu|vulkan]    Stop: podman stop skywitness-llm
set -eu
models=${SKYWITNESS_MODELS:-$HOME/.local/share/skywitness/models}
case ${2:-vulkan} in
    cpu) image=server; gpu= ;;
    vulkan) image=server-vulkan; gpu="--device /dev/dri --group-add keep-groups" ;;
    *) echo "second argument must be cpu or vulkan" >&2; exit 2 ;;
esac
# shellcheck disable=SC2086  # $gpu holds several options
exec podman run -d --rm --name skywitness-llm --security-opt=label=disable $gpu \
    -v "$models:/models:ro" -p 127.0.0.1:8080:8080 "ghcr.io/ggml-org/llama.cpp:$image" \
    -m "/models/$1" --host 0.0.0.0 --port 8080 -c 4096 -np 1 -t 8 -ngl 99 --reasoning-budget 0
