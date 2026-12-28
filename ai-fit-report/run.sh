#!/usr/bin/env bash
# One command: fetch the companies' public pages, reuse the saved model answers in runs/, check them,
# and print every number in the README. A model call happens only for an answer that isn't saved
# (needs OPENROUTER_API_KEY). REFRESH=1 calls the models again for everything.
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${OPENROUTER_API_KEY:-}" ] || echo "OPENROUTER_API_KEY isn't set: fine while every answer is in runs/"
export PYDANTIC_AI_NO_BANNER=1 PYDANTIC_AI_NO_VERSION_CHECK=1 PYTHONWARNINGS=ignore

mkdir -p output
uv run --frozen report.py | tee output/run_output.txt
# A static copy of the notebook with its outputs, for reading without Python.
uv run --frozen marimo export html report.py -o output/report.html >/dev/null

# REPEATS=1 also scores the two repeat runs of the vendor check (Step 7) saved in vendor-repeats/.
if [ "${REPEATS:-}" = "1" ]; then
  for repeat in vendor-repeats/run2 vendor-repeats/run3; do
    runs=$(mktemp -d)
    cp runs/*.report.json runs/*.check.json runs/*.baseline.json runs/*.overlap.json "$repeat"/*.vendor.json "$runs"/
    mkdir -p "$repeat/output"
    RUNS_DIR="$runs" OUT_DIR="$repeat/output" REVIEW_FILE=review/findings.csv uv run --frozen report.py >/dev/null
    uv run --frozen python - "$repeat" <<'PY' | tee -a output/run_output.txt
import json, sys
summary = json.load(open(f"{sys.argv[1]}/output/summary.json"))
cost = sum(c["vendor check cost $"] for c in summary["companies"])
print(sys.argv[1], summary["vendor check"], f"vendor check cost ${cost:.2f}")
PY
    rm -rf "$runs"
  done
fi
