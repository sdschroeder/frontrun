#!/usr/bin/env bash
# doctor.sh - structure health-check for Frontrun. No API spend.
# Confirms a fresh clone has everything it needs before a run.
set -uo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
pass=0; fail=0; warn=0

ok()   { printf "  ok   %s\n" "$1"; pass=$((pass+1)); }
bad()  { printf "  FAIL %s\n" "$1"; fail=$((fail+1)); }
note() { printf "  warn %s\n" "$1"; warn=$((warn+1)); }

have_file() { [ -f "$ROOT/$1" ] && ok "$1" || bad "missing file: $1"; }
have_dir()  { [ -d "$ROOT/$1" ] && ok "$1/" || bad "missing dir: $1/"; }

echo "Frontrun doctor"
echo

echo "governance:"
for f in README.md AGENTS.md LICENSE VERSION 00-start-here.md install.sh doctor.sh .gitignore; do
  have_file "$f"
done

echo "plugin manifests:"
have_file ".claude-plugin/plugin.json"
have_file ".claude-plugin/marketplace.json"
have_file ".codex-plugin/plugin.json"

echo "skills:"
for s in frontrun source-intake voice-extractor objection-mapper angle-synthesizer brief-forge; do
  have_file "skills/$s/SKILL.md"
done

echo "schemas:"
for s in voice-evidence-card market-voice-run run-manifest; do
  have_file "shared/schemas/$s.schema.json"
done

echo "scripts:"
have_file "scripts/normalize_sources.py"
have_file "scripts/validate_run.py"

echo "docs + examples:"
have_file "docs/how-to-get-raw-voice.md"
have_file "examples/sanitized-input-sample.csv"
have_dir  "examples/sample-run-saas"
have_dir  "examples/sample-run-dtc"
have_dir  "examples/sample-run-fast"

echo "json well-formed:"
for j in shared/schemas/voice-evidence-card.schema.json \
         shared/schemas/market-voice-run.schema.json \
         shared/schemas/run-manifest.schema.json \
         .claude-plugin/plugin.json .claude-plugin/marketplace.json .codex-plugin/plugin.json; do
  if [ -f "$ROOT/$j" ]; then
    if python3 -c "import json,sys; json.load(open('$ROOT/$j'))" 2>/dev/null; then ok "valid json: $j"; else bad "invalid json: $j"; fi
  fi
done

echo "python:"
if python3 -c "import sys; assert sys.version_info >= (3,8)" 2>/dev/null; then ok "python3 >= 3.8"; else bad "python3 >= 3.8 required"; fi
if python3 -c "import jsonschema" 2>/dev/null; then ok "jsonschema installed"; else note "jsonschema not installed (pip install jsonschema for full validation)"; fi
python3 "$ROOT/scripts/validate_run.py" --help >/dev/null 2>&1 && ok "validate_run.py runs" || bad "validate_run.py broken"
python3 "$ROOT/scripts/normalize_sources.py" --help >/dev/null 2>&1 && ok "normalize_sources.py runs" || bad "normalize_sources.py broken"

echo "validate golden runs:"
for run in examples/sample-run-saas examples/sample-run-dtc examples/sample-run-fast; do
  if [ -d "$ROOT/$run" ]; then
    if python3 "$ROOT/scripts/validate_run.py" "$ROOT/$run" >/dev/null 2>&1; then ok "$run validates"; else bad "$run does not validate (run: python3 scripts/validate_run.py $run)"; fi
  fi
done

echo
echo "pass=$pass fail=$fail warn=$warn"
[ "$fail" -eq 0 ] && { echo "healthy."; exit 0; } || { echo "needs attention."; exit 1; }
