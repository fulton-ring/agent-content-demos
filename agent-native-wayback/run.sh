#!/usr/bin/env bash
# One command: run the notebook as a script. It queries the Internet Archive, Arquivo.pt and
# Common Crawl (all free, no keys), writes outputs/*.csv and prints the numbers the README quotes.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p outputs
uv run wayback_as_of.py | tee outputs/last-run.txt
