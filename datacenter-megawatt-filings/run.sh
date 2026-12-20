#!/usr/bin/env bash
# One command: download every cited document, check each quote on its page, compare the figures, and
# write results/ (CSV tables and notebook.html, the notebook with its outputs). Every number in README.md comes from this run.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
mkdir -p results
uv run notebook.py 2>&1 | tee results/run_log.txt
uv run marimo export html notebook.py -o results/notebook.html
