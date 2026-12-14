#!/usr/bin/env bash
# One command: download the 10 reports, OCR the 18 pages, rescore the saved model reads and write results/.
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
command -v tesseract >/dev/null || { echo "tesseract is needed: apt install tesseract-ocr (or brew install tesseract)"; exit 1; }
mkdir -p results
PYDANTIC_AI_NO_BANNER=1 uv run --frozen totals_check.py | tee results/run-output.txt
