#!/usr/bin/env bash
# Install (or reinstall) the launchd job that backs up Igor's master Claude folder to his Google
# Drive once a day (folder_backup.py). It fires at 11:00 and 16:00 local time: the first run of the
# day makes the backup and the second does nothing, unless the first one failed or the Mac was off.
# A run missed while the Mac sleeps fires on wake. Output: .claude/folder_backup.log (gitignored).
#   bash bots/install_folder_backup.sh                      install, ENCRYPTED, and make the first backup now
#   bash bots/install_folder_backup.sh --with-claude-home   the same, plus Claude Code's own files under ~/.claude
#   bash bots/install_folder_backup.sh --plain              not encrypted (the archive holds API keys and personal data)
#   bash bots/install_folder_backup.sh --status             is it loaded, how does it run, what is in Drive
#   bash bots/install_folder_backup.sh --remove             stop and uninstall (backups and passphrase stay)
# Encrypted is the default: the passphrase is created in the macOS Keychain on first install and
# never printed. Igor must keep a copy of it somewhere else, or a backup cannot be opened once this
# Mac is gone (the steps are printed below and in bots/README.md).
set -euo pipefail
LABEL="com.clearerthinking.folder-backup"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
LOG="$REPO/.claude/folder_backup.log"
PY="$REPO/.venv/bin/python"
source "$REPO/bots/launchd_python_job.sh"   # job_* functions, PLIST

args=(--encrypt)
action="install"
for arg in "$@"; do
  case "$arg" in
    --plain) args=("${args[@]/--encrypt/}") ;;
    --with-claude-home) args+=("$arg") ;;
    --status) action="status" ;;
    --remove) action="remove" ;;
    *) echo "Unknown option: $arg (see the top of this file)" >&2; exit 2 ;;
  esac
done
run_args=()
for arg in "${args[@]}"; do [[ -n "$arg" ]] && run_args+=("$arg"); done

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

encrypted="no"
for arg in ${run_args[@]+"${run_args[@]}"}; do [[ "$arg" == "--encrypt" ]] && encrypted="yes"; done
if [[ "$encrypted" == "yes" ]]; then
  (cd "$REPO" && "$PY" folder_backup.py --create-passphrase)
fi

job_write "$LOG" "11:00 16:00" folder_backup.py ${run_args[@]+"${run_args[@]}"}
job_start
echo "Installed $LABEL and started the first backup; follow it with: tail -f \"$LOG\""
echo "Check: bash bots/install_folder_backup.sh --status    Undo: bash bots/install_folder_backup.sh --remove"
if [[ "$encrypted" == "yes" ]]; then
  echo "KEEP A COPY OF THE PASSPHRASE outside this Mac (password manager). To copy it to the clipboard:"
  echo "  security find-generic-password -s claude-folder-backup -w | pbcopy"
fi
