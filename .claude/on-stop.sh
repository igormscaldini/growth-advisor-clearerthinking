#!/usr/bin/env bash
# Claude Code Stop / SessionEnd hook for this project. Registered twice: in the master folder's
# .claude/settings.json (where Igor starts Claude Code; three levels up since 2026-12-16) and in this repo's own
# .claude/settings.local.json (for a session started here).
#   1. auto-commit + push the working tree (Igor's original auto-push behaviour)
#   2. digest this conversation into the advisor's encrypted memory, in the background so
#      the turn isn't blocked (see advisor_conversations.py)
# Hook JSON (session_id, transcript_path, hook_event_name) arrives on stdin.
REPO_DIR="$(cd "$(dirname "$0")/.." && pwd)"
INPUT="$(cat)"

"$REPO_DIR/.claude/auto-push.sh"

printf '%s' "$INPUT" | nohup "$REPO_DIR/.venv/bin/python" "$REPO_DIR/advisor_conversations.py" --hook \
  >> "$REPO_DIR/.claude/digest.log" 2>&1 &

exit 0
