#!/usr/bin/env bash
# One command: download the MaxIntel tracker, score the 20 researched cases in research/, write outputs/.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
mkdir -p outputs
uv run notebook.py 2>&1 | tee outputs/run_log.txt
