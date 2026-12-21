#!/usr/bin/env bash
# Install (or reinstall) the launchd job that copies Granola meeting notes into the advisor's
# encrypted memory (granola_sync.py) on this Mac at 08:30, 12:30, 16:30 and 20:30 local time.
# A run missed while the Mac sleeps fires on wake. Output: .claude/granola_sync.log (gitignored).
#   bash bots/install_granola_sync.sh            install + run once now
#   bash bots/install_granola_sync.sh --remove   stop and uninstall
set -euo pipefail
LABEL="com.clearerthinking.granola-sync"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
source "$REPO/bots/launchd_python_job.sh"   # job_* functions; why the job starts Python.app is explained there

job_stop
if [[ "${1:-}" == "--remove" ]]; then
  job_remove
  echo "Removed $LABEL."
  exit 0
fi

job_write "$REPO/.claude/granola_sync.log" "8:30 12:30 16:30 20:30" granola_sync.py
job_start
echo "Installed $LABEL and started a first run; follow it with: tail -f \"$REPO/.claude/granola_sync.log\""
