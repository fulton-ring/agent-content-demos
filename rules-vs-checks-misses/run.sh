#!/usr/bin/env bash
# One command: read this repo's issues, comments, PRs and label events from GitHub's API, join them to the
# committed labels in data/, check the project folders on disk, and print every number in the README.
# Set GITHUB_TOKEN to lift GitHub's 60-calls-an-hour limit for unauthenticated reads (one run makes about 50).
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${GITHUB_TOKEN:-}" ] || echo "GITHUB_TOKEN isn't set: using unauthenticated GitHub calls (60 an hour)"

mkdir -p results
uv run --frozen rules_vs_checks.py | tee results/run_output.txt
