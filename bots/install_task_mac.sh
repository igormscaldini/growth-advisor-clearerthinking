#!/usr/bin/env bash
# The Mac half of the email task bot (bots/TASK_BOT.md, "Tasks for your Mac"): a launchd job that
# runs task_mac.py every minute while this Mac is awake. It picks up the task emails the cloud bot
# labelled "Claude tasks/For Mac" and carries each one out with Claude Code in the master folder.
#   bash bots/install_task_mac.sh            install (or reinstall), test, then switch the hand-over on
#   bash bots/install_task_mac.sh --status   is it loaded, is the hand-over on, what is waiting
#   bash bots/install_task_mac.sh --remove   switch the hand-over off, stop and uninstall
# The hand-over switch is the GitHub repository variable TASK_MAC_ENABLED (read by task-bot.yml):
# without it the cloud bot never labels anything for the Mac and behaves as it always did.
set -euo pipefail
LABEL="com.clearerthinking.task-mac"
REPO="$(cd "$(dirname "$0")/.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"
PY="$REPO/.venv/bin/python"
GH_REPO="$(git -C "$REPO" remote get-url origin | sed -E 's#(git@github.com:|https://github.com/)##; s#\.git$##')"
STATE_DIR="$(cd "$REPO" && "$PY" -c 'import task_mac as t; print(t.state_dir(t.workspace()))')"
LOG="$STATE_DIR/task_mac.log"
BEAT="$STATE_DIR/heartbeat"

handover() { gh variable get TASK_MAC_ENABLED --repo "$GH_REPO" 2>/dev/null || echo "(not set)"; }

if [[ "${1:-}" == "--status" ]]; then
  if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then echo "Job: loaded ($LABEL)"; else echo "Job: NOT loaded"; fi
  echo "Hand-over switch (TASK_MAC_ENABLED): $(handover)"
  if [[ -f "$BEAT" ]]; then echo "Last run that reached Gmail: $(cat "$BEAT")"; else echo "Last run that reached Gmail: never"; fi
  (cd "$REPO" && "$PY" task_mac.py --dry-run) || true
  if [[ -f "$LOG" ]]; then echo "Last log lines ($LOG):"; tail -5 "$LOG"; fi
  exit 0
fi

if [[ "${1:-}" == "--remove" ]]; then
  # Off first, so the cloud bot stops handing over before the Mac stops listening.
  gh variable set TASK_MAC_ENABLED --body 0 --repo "$GH_REPO"
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "Removed $LABEL and switched the hand-over off. Emails already labelled \"Claude tasks/For Mac\" stay untouched."
  exit 0
fi

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true

# Same reason as install_granola_sync.sh: macOS judges a background job's right to read ~/Documents
# by the program launchd starts, and only Python.app (which has Full Disk Access) passes.
REAL="$("$PY" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
APP_BIN="$(dirname "$(dirname "$REAL")")/Resources/Python.app/Contents/MacOS/Python"
PROGRAM="$PY"
VENV_ENV=""
if [[ -x "$APP_BIN" ]]; then
  PROGRAM="$APP_BIN"
  VENV_ENV="<key>__PYVENV_LAUNCHER__</key><string>$PY</string>"
fi

mkdir -p "$HOME/Library/LaunchAgents" "$STATE_DIR"
cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$PROGRAM</string>
    <string>$REPO/task_mac.py</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    $VENV_ENV
  </dict>
  <key>StartInterval</key><integer>60</integer>
  <key>RunAtLoad</key><true/>
  <key>ProcessType</key><string>Background</string>
  <key>StandardOutPath</key><string>$LOG</string>
  <key>StandardErrorPath</key><string>$LOG</string>
</dict>
</plist>
PLIST_EOF
plutil -lint "$PLIST" >/dev/null

# Test before anything is switched on. First from this terminal: can the task mail be read?
echo "Checking Gmail access..."
(cd "$REPO" && "$PY" task_mac.py --dry-run)

# Then the background job itself: it writes a heartbeat once it has run and reached Gmail.
rm -f "$BEAT"
launchctl bootstrap "$DOMAIN" "$PLIST"
echo "Waiting for the background job's first run..."
for _ in $(seq 1 30); do
  [[ -f "$BEAT" ]] && break
  sleep 2
done
if [[ ! -f "$BEAT" ]]; then
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "The background job did not complete a run within a minute, so nothing was switched on and the job was removed."
  if [[ -f "$LOG" ]]; then echo "Its log ($LOG) ends with:"; tail -5 "$LOG"; fi
  echo "If the log says 'Operation not permitted': give Python.app Full Disk Access (bots/README.md, Granola section), then run this again."
  exit 1
fi

gh variable set TASK_MAC_ENABLED --body 1 --repo "$GH_REPO"
echo "Installed $LABEL (every minute while the Mac is awake) and switched the hand-over on."
echo "Try it: email your +claude address an instruction that starts with the word mac."
echo "Log: tail -f \"$LOG\"    Stop: bash bots/install_task_mac.sh --remove"
