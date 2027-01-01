#!/usr/bin/env bash
# One command: run the notebook as a script, so every file in results/ comes from the code a
# reader sees in notebook.py. Downloads are cached in ~/.cache/chemical-plane-skipped-incidents
# (or $CHEM_PLANE_CACHE).
set -euo pipefail
cd "$(dirname "$0")"
uv run notebook.py
