#!/usr/bin/env bash
# One command: read the committed GitHub snapshot and saved model answers, and print every number in the README.
# A model call is made only for an answer that isn't saved yet (needs OPENROUTER_API_KEY).
# AUDIT_REFRESH=1 pulls a fresh snapshot from GitHub first (set GITHUB_TOKEN; new comments mean new model calls).
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${OPENROUTER_API_KEY:-}" ] || echo "OPENROUTER_API_KEY isn't set: fine while every answer is in answers/"
export PYDANTIC_AI_NO_BANNER=1 PYTHONWARNINGS=ignore

mkdir -p results
uv run --frozen audit.py | tee results/run_output.txt
