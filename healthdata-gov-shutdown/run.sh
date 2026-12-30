#!/usr/bin/env bash
# One command: build the before-list from Harvard LIL's Data.gov archive and Common Crawl, check every dataset
# against healthdata.gov, Data.gov and the archives, and write outputs/.
# The notebook runs as a script, so the numbers come from the code a reader sees.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p outputs
uv run healthdata_gov_shutdown.py | tee outputs/last-run.txt
