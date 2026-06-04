#!/usr/bin/env bash
# install.sh - install the Frontrun skills into an agent's skills directory.
# Usage:
#   ./install.sh codex            install into ~/.codex/skills/
#   ./install.sh claude           install into ~/.claude/skills/
#   ./install.sh --dir <path>     install into an explicit skills directory
set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="$REPO_DIR/skills"

usage() {
  echo "Usage: ./install.sh [codex|claude|--dir <path>]"
  echo "  codex         install into ~/.codex/skills/"
  echo "  claude        install into ~/.claude/skills/"
  echo "  --dir <path>  install into an explicit skills directory"
}

case "${1:-}" in
  codex)  DEST="$HOME/.codex/skills" ;;
  claude) DEST="$HOME/.claude/skills" ;;
  --dir)
    DEST="${2:-}"
    if [ -z "$DEST" ]; then
      echo "Error: --dir requires a path."
      usage
      exit 1
    fi
    ;;
  *)
    usage
    exit 1
    ;;
esac

if [ ! -d "$SRC" ]; then
  echo "Error: skills directory not found at $SRC"
  exit 1
fi

mkdir -p "$DEST"
for skill in "$SRC"/*/; do
  name="$(basename "$skill")"
  rm -rf "$DEST/$name"
  cp -R "${skill%/}" "$DEST/$name"
done

echo "Installed Frontrun skills into $DEST:"
ls -1 "$DEST"
echo
echo "Restart your agent to pick up the new skills."
echo
echo "Note: this registers the SKILLS for discovery only. The scripts, schemas,"
echo "templates, and validation (scripts/validate_run.py, shared/schemas, etc.)"
echo "live in the repo. For the full kit, clone or copy the repo into a workspace"
echo "your agent can read and run from the repo root, then open 00-start-here.md."
