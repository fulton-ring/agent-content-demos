#!/usr/bin/env bash
# One command: run every case in the notebook against a local SQLite sandbox, write results/ and print the table.
# No API key, no network calls from the agent: the model is scripted and send_email only writes a local row.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
export PYDANTIC_AI_NO_BANNER=1 PYDANTIC_AI_NO_VERSION_CHECK=1
mkdir -p results
uv run --frozen kill_switch_test.py | tee results/run_output.txt
