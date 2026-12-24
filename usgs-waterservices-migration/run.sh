#!/usr/bin/env bash
# One command: call each legacy WaterServices / NWISWeb URL and its Water Data API replacement,
# compare values, time both, and write outputs/results.csv and outputs/summary.txt.
# The notebook runs as a script, so the numbers come from the code a reader sees.
# Takes about 2 minutes now; longer as USGS raises the legacy delay (60 s a request from 2027-02-01).
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p outputs
uv run migration_check.py | tee outputs/last-run.txt
