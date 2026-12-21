#!/usr/bin/env bash
# Install (or reinstall) the launchd job that copies Igor's Notion pages (his planner in his own
# workspace, plus the team docs edited lately in the team's) into the advisor's encrypted memory
# (notion_sync.py) on this Mac at 07:45 and 19:45 local time, so the Friday letter reads a copy from
# that morning or the evening before. It also creates any missing Notion login entry in Claude Code
# (one per workspace); signing an entry in is done by hand, once, with the command it prints.
# A run missed while the Mac sleeps fires on wake. Output: .claude/notion_sync.log (gitignored).
#   bash bots/install_notion_sync.sh            install + run once now
#   bash bots/install_notion_sync.sh --remove   stop and uninstall
set -euo pipefail
LABEL="com.clearerthinking.notion-sync"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
source "$REPO/bots/launchd_python_job.sh"   # job_* functions; why the job starts Python.app is explained there

job_stop
if [[ "${1:-}" == "--remove" ]]; then
  job_remove
  echo "Removed $LABEL."
  exit 0
fi

"$REPO/.venv/bin/python" "$REPO/notion_sync.py" --add-logins \
  || echo "Could not check the Notion login entries: run '.venv/bin/python notion_sync.py --add-logins' by hand."
job_write "$REPO/.claude/notion_sync.log" "7:45 19:45" notion_sync.py
job_start
echo "Installed $LABEL and started a first run; follow it with: tail -f \"$REPO/.claude/notion_sync.log\""
