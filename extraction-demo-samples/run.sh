#!/usr/bin/env bash
# One command: run the three notebooks as scripts, in order, so every number comes from the code the reader sees.
#   ./run.sh                makes the samples, reads them with both models, scores them, builds the review pages
#   ./run.sh --screenshots  also retakes screenshots/ from the review pages
set -euo pipefail
cd "$(dirname "$0")"

command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${OPENROUTER_API_KEY:-}" ] || { echo "OPENROUTER_API_KEY is needed"; exit 1; }
[ -f ../k1-extraction-review-queue/1_documents.py ] || { echo "Run this from a full checkout: it reuses ../k1-extraction-review-queue"; exit 1; }

export PYDANTIC_AI_NO_BANNER=1
if [ "${1:-}" = "--screenshots" ]; then
  export DEMO_SCREENSHOTS=1
  [ -n "${CHROMIUM_PATH:-}" ] || uv run playwright install chromium
fi
uv run 1_samples.py
uv run 2_extract.py
uv run 3_results.py

# Keep this run's results and import files next to the code, as the sample outputs.
out="${DEMO_OUTPUT_DIR:-output}"
mkdir -p sample_output
cp "$out/results.md" "$out/import/ap_bill_import.csv" "$out/import/k1_import.csv" sample_output/
echo "Done. Results: $out/results.md. Review pages: $out/review/index.html"
