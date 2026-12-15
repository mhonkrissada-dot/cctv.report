#!/usr/bin/env bash
# Full check for the single-file app: syntax, lint, type check, browser regression.
# Usage: bash tests/check.sh            (needs node, eslint, tsc, python3 + playwright)
set -euo pipefail
cd "$(dirname "$0")/.."

echo "== extract inline scripts"
python3 tests/extract.py

echo "== syntax (node --check)"
node --check build/app.js

echo "== lint (eslint, eslint.config.mjs)"
eslint build/app.js

echo "== type check (tsc --checkJs, non-strict)"
# The app is plain JS without JSDoc, so tsc cannot know that querySelector() returns an <input>
# and reports TS2339/TS2551 ("property value/dataset does not exist on Element"). Those two codes
# are DOM typing noise; every other diagnostic fails the check.
out=$(tsc --allowJs --checkJs --noEmit --strict false --target es2020 --lib es2020,dom,dom.iterable \
      --skipLibCheck build/app.js 2>&1 || true)
bad=$(printf '%s\n' "$out" | grep 'error TS' | grep -v 'TS2339\|TS2551' || true)
if [ -n "$bad" ]; then printf '%s\n' "$bad"; exit 1; fi
echo "ok ($(printf '%s\n' "$out" | grep -c 'error TS' || true) DOM typing notices ignored)"

echo "== browser regression"
python3 tests/regression.py "$@"
