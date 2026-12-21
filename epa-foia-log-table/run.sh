#!/usr/bin/env bash
# One command: list and download every EPA FOIA log, extract the three sample years, then run all 26 logs.
# Every number in the README comes from these notebooks; the HTML exports show their outputs.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }

uv run 1_inventory.py
uv run 2_extract.py
uv run 3_full_run.py
for notebook in 1_inventory 2_extract 3_full_run; do
  uv run marimo export html "$notebook.py" -o "outputs/$notebook.html" --force
done
