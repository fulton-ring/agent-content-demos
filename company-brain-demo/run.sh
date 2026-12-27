#!/usr/bin/env bash
# Builds any company not yet built, runs the eval, and screenshots the first-minute pages.
# Needs OPENROUTER_API_KEY. REBUILD=1 rewrites the sample documents and questions (then check the answer key by hand).
set -euo pipefail
cd "$(dirname "$0")"
export PYDANTIC_AI_NO_BANNER=1
uv run build.py
uv run eval.py
if command -v node >/dev/null && node -e "require('playwright')" 2>/dev/null; then
  node screenshot.mjs
else
  echo "playwright for node not found: open results/page-*.html in a browser instead"
fi
