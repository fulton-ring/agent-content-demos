#!/usr/bin/env bash
# One command: list and download every EPA FOIA log, then extract the three sample years.
# Every number in the README comes from these two notebooks; the HTML exports show their outputs.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }

uv run 1_inventory.py
uv run 2_extract.py
uv run marimo export html 1_inventory.py -o outputs/1_inventory.html --force
uv run marimo export html 2_extract.py -o outputs/2_extract.html --force
