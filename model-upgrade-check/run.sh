#!/usr/bin/env bash
# One command: rerun the 45 hand-labelled calls of agent-report-audit/ on the 5.6 models and print every number in
# the README. Saved answers in answers/ are reused; a model call is made only for one that isn't saved yet
# (needs OPENROUTER_API_KEY).
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${OPENROUTER_API_KEY:-}" ] || echo "OPENROUTER_API_KEY isn't set: fine while every answer is in answers/"
export PYDANTIC_AI_NO_BANNER=1 PYTHONWARNINGS=ignore

mkdir -p results
uv run --frozen upgrade.py | tee results/run_output.txt
