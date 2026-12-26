#!/usr/bin/env bash
# One command: run the notebook as a script, so every number comes from the code the reader sees.
#   ./run.sh                drafts the six RFQs (needs OPENROUTER_API_KEY), writes outputs/
#   ./run.sh --screenshot   also retakes outputs/quote_page.png from outputs/quote_page.html
set -euo pipefail
cd "$(dirname "$0")"
command -v uv >/dev/null || { echo "uv is needed: https://docs.astral.sh/uv/getting-started/installation/"; exit 1; }
[ -n "${OPENROUTER_API_KEY:-}" ] || { echo "OPENROUTER_API_KEY is needed"; exit 1; }
export PYDANTIC_AI_NO_BANNER=1 PYDANTIC_AI_NO_VERSION_CHECK=1
uv run quote_assistant.py
if [ "${1:-}" = "--screenshot" ]; then
  uv run python - <<'PY'
from pathlib import Path
from playwright.sync_api import sync_playwright

page_file = Path("outputs/quote_page.html").resolve()
with sync_playwright() as p:
    browser = p.chromium.launch()
    page = browser.new_page(viewport={"width": 1400, "height": 900}, device_scale_factor=2)
    page.goto(page_file.as_uri())
    page.wait_for_timeout(1500)
    page.screenshot(path="outputs/quote_page.png", clip={"x": 0, "y": 0, "width": 1400, "height": 1250})
    browser.close()
PY
fi
