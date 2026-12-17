#!/usr/bin/env bash
# Builds the production Dockerfile and proves readiness without publishing any ports.
set -euo pipefail
docker build -t mk-route:dev .
name="mk-private-${RANDOM}-$$"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run --name "$name" -d --network none --read-only --cap-drop ALL \
  --security-opt no-new-privileges --memory 256m --cpus 1 --pids-limit 64 \
  --tmpfs /keys:mode=0700,uid=65532,gid=65532 -w /keys -e MK_CREDENTIALS=/keys \
  --entrypoint /bin/sh mk-route:dev -ec 'mk-route init && exec mk-route forward 127.0.0.1:41403 127.0.0.1:41601'
sleep 2
docker exec "$name" mk-route health 127.0.0.1:41403 | python3 -c 'import json,sys
d=json.load(sys.stdin)
assert d["available"] and d["target"]=="127.0.0.1:41601"'
