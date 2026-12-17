#!/usr/bin/env bash
# Reproducible Linux relay source bundle. Include only known paths from HEAD.
set -euo pipefail
cd "$(dirname "$0")/.."
mkdir -p dist
out=dist/MKRoute-relay.tar.gz
git archive --format=tar --prefix=MKRoute-relay/ HEAD -- \
  Cargo.toml Cargo.lock Dockerfile .dockerignore ':(glob)src/**/*.rs' \
  ops/README.md ops/cost.py ops/cost.csv ops/mk-route-fleet.service ops/fleet.py ops/monitor.py ops/regions.example.json \
  ops/test-container.sh ops/test_fleet.py control cloud | gzip -n > "$out"
(cd dist && sha256sum MKRoute-relay.tar.gz > MKRoute-relay.tar.gz.sha256)
