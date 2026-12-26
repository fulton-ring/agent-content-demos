#!/usr/bin/env bash
# One command: build both monthly reports into output/ and print their checks, cost and timing.
# Needs network access to data.transportation.gov. With OPENROUTER_API_KEY set, the summaries are drafted again
# (about $0.08 for both); without it, the drafts saved by the last run are reused.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
mkdir -p output
export PYDANTIC_AI_NO_BANNER=1
uv run --frozen pytest -q tests
uv run --frozen 1_carrier_report.py | tee output/carrier-run.txt
uv run --frozen 2_agency_report.py | tee output/agency-run.txt
