#!/usr/bin/env bash
# One command: run the notebook as a script, so every table and the figure in results/ come
# from the code a reader sees in notebook.py.
set -euo pipefail
cd "$(dirname "$0")"
uv run notebook.py
