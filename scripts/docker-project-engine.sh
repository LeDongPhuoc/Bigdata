#!/bin/sh
# Docker Desktop WSL fallback for this project; no reset, prune or volume changes.
set -eu
base=$(CDPATH= cd -- "$(dirname -- "$0")/.." && pwd)
engine_pid=$(pidof dockerd || true)
if [ -z "$engine_pid" ]; then
  echo 'Docker Engine is not running. Start Docker Desktop first.' >&2
  exit 1
fi
engine_pid=${engine_pid%% *}
export DOCKER_CONFIG="$base/build/tinix-normalization/docker-config"
exec nsenter -t "$engine_pid" -m -r /mnt/host/wsl/docker-desktop/cli-tools/usr/bin/docker -H unix:///var/run/docker.raw.sock "$@"
