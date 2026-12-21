#!/usr/bin/env bash
# Install (or reinstall) the launchd job that backs up Igor's master Claude folder to his Google
# Drive once a day (folder_backup.py). It fires at 11:00 and 16:00 local time: the first run of the
# day makes the backup and the second does nothing, unless the first one failed or the Mac was off.
# A run missed while the Mac sleeps fires on wake. Output: .claude/folder_backup.log (gitignored).
#   bash bots/install_folder_backup.sh             install (or reinstall, keeping the mode it has) and back up now
#   bash bots/install_folder_backup.sh --status    is it loaded, how does it run, what is in Drive
#   bash bots/install_folder_backup.sh --remove    stop and uninstall (backups in Drive and any passphrase stay)
# Two choices, each with a flag for either side. A flag that is not given keeps what the installed
# job already does, so a plain reinstall (after the folder moved, say) never changes the mode.
#   --plain | --encrypt                  the archive as it is, or encrypted with a Keychain passphrase
#   --with-claude-home | --folder-only   also pack Claude Code's own files under ~/.claude, or not
# First install with no flags = Igor's choice of 2026-12-21: not encrypted, with Claude Code's own files.
# With --encrypt the passphrase is created in the macOS Keychain and never printed; Igor must then
# keep a copy of it somewhere else, or no backup can be opened once this Mac is gone.
set -euo pipefail
LABEL="com.clearerthinking.folder-backup"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$REPO/.claude/folder_backup.log"
PY="$REPO/.venv/bin/python"
source "$REPO/bots/launchd_python_job.sh"   # job_* functions, PLIST

encrypt="no"
claude_home="yes"
if [[ -f "$PLIST" ]]; then   # the installed job's own arguments are the record of the current mode
  if grep -q -- "--encrypt" "$PLIST"; then encrypt="yes"; else encrypt="no"; fi
  if grep -q -- "--with-claude-home" "$PLIST"; then claude_home="yes"; else claude_home="no"; fi
fi
action="install"
for arg in "$@"; do
  case "$arg" in
    --encrypt) encrypt="yes" ;;
    --plain) encrypt="no" ;;
    --with-claude-home) claude_home="yes" ;;
    --folder-only) claude_home="no" ;;
    --status) action="status" ;;
    --remove) action="remove" ;;
    *) echo "Unknown option: $arg (see the top of this file)" >&2; exit 2 ;;
  esac
done

if [[ "$action" == "status" ]]; then
  if job_loaded; then echo "Job: loaded ($LABEL), at 11:00 and 16:00"; else echo "Job: NOT loaded"; fi
  if [[ -f "$PLIST" ]]; then
    if grep -q -- "--encrypt" "$PLIST"; then echo "Archive: encrypted"; else echo "Archive: NOT encrypted"; fi
    if grep -q -- "--with-claude-home" "$PLIST"; then echo "Also packs: Claude Code's own files under ~/.claude"; fi
  fi
  (cd "$REPO" && "$PY" folder_backup.py --status)
  if [[ -f "$LOG" ]]; then echo "Last log lines:"; tail -3 "$LOG"; fi
  exit 0
fi

job_stop
if [[ "$action" == "remove" ]]; then
  job_remove
  echo "Removed $LABEL. The backups in Google Drive and the Keychain passphrase were left alone."
  exit 0
fi

run_args=()
if [[ "$encrypt" == "yes" ]]; then
  (cd "$REPO" && "$PY" folder_backup.py --create-passphrase)
  run_args+=(--encrypt)
fi
if [[ "$claude_home" == "yes" ]]; then run_args+=(--with-claude-home); fi

job_write "$LOG" "11:00 16:00" folder_backup.py ${run_args[@]+"${run_args[@]}"}
job_start
echo "Installed $LABEL (encrypted: $encrypt, Claude Code's own files: $claude_home) and started a backup run."
echo "Follow it: tail -f \"$LOG\"    Check: bash bots/install_folder_backup.sh --status    Undo: --remove"
if [[ "$encrypt" == "yes" ]]; then
  echo "KEEP A COPY OF THE PASSPHRASE outside this Mac (password manager). To copy it to the clipboard:"
  echo "  security find-generic-password -s claude-folder-backup -w | pbcopy"
fi
