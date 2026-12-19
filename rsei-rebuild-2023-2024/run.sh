#!/usr/bin/env bash
# One command: run the notebook as a script, so every table and figure in results/ comes from
# the code a reader sees in notebook.py. First run downloads ~1.3 GB into data/ (about 10 min).
set -euo pipefail
cd "$(dirname "$0")"
uv run notebook.py
