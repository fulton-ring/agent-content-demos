#!/usr/bin/env bash
# Runs the notebook as a script, so the published numbers come from the code the reader sees.
# Model answers are committed in answers/, so this needs no API key unless you delete them.
set -euo pipefail
cd "$(dirname "$0")"
export PYDANTIC_AI_NO_BANNER=1
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${OPENROUTER_API_KEY:-}" ] || echo "OPENROUTER_API_KEY is not set: fine while every answer is in answers/"
uv run --frozen pending_declarations.py
echo "Results written to results/"
