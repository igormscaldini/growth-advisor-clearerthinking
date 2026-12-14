#!/usr/bin/env bash
# Copies the Unstuck host page sources (template, stylesheet, images) from this repo into the
# team repo clearer-thinking-programs-static, which renders programs.clearerthinking.org/unstuck.
# This repo is the source of truth; the copies in the team repo are never edited by hand.
# After running: commit and push the team repo on a feature branch (never main from an agent).
set -euo pipefail
SRC="$(cd "$(dirname "$0")" && pwd)/assets"
TEAM="${TEAM_REPO:-$(cd "$(dirname "$0")/../.." && pwd)/programs-static}"   # the team repo clone, beside this repo
DEST="$TEAM/src/data/programs/unstuck"
[ -d "$TEAM/.git" ] || { echo "team repo not found at $TEAM" >&2; exit 1; }
mkdir -p "$DEST/static/img"
cp "$SRC/host/template.liquid" "$DEST/template.liquid"
cp "$SRC/host/style.css" "$DEST/static/style.css"
cp "$SRC/host/community.js" "$DEST/static/community.js"
# the per-item SVGs only (the Recraft sheets in assets/src stay here)
rm -f "$DEST"/static/img/*.svg
cp "$SRC"/owl-*.svg "$SRC"/cause-*.svg "$SRC"/ct-logo.svg "$SRC"/unstuck-egg.svg "$DEST/static/img/"
cd "$TEAM" && git status --short -- src/data/programs/unstuck | sed 's/^/  /'
echo "synced to $DEST"
