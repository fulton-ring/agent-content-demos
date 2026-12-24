#!/usr/bin/env bash
# Run the notebook as a script, so every number in outputs/ comes from the code the reader sees.
# Free: no API keys. Probes the live server, takes about a minute.
set -euo pipefail
cd "$(dirname "$0")"
uv sync --quiet
uv run cis_check.py
