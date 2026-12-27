#!/usr/bin/env bash
# One command: download the NWS notice list and NCEI alerts, test each named replacement, look for copies,
# and write outputs/retirements.csv, outputs/summary.json and outputs/last-run.txt.
# The notebook runs as a script, so the numbers come from the code a reader sees. Takes a few minutes.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p outputs
uv run retirements.py | tee outputs/last-run.txt
