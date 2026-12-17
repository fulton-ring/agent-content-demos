#!/usr/bin/env bash
# One command: run the notebook as a script, so every file in results/ comes from the code a
# reader sees in notebook.py. NSI_STATES=DE,RI ./run.sh runs a few states instead of all 51.
set -euo pipefail
cd "$(dirname "$0")"
uv run notebook.py
