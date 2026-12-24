#!/usr/bin/env bash
# Runs the current notebook; the corrected sampler may differ from the committed historical sample.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p outputs
uv run geoparquet_2.py 2>&1 | tee outputs/run.log
