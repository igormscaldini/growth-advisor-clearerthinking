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
LAUNCHER="$STATE_DIR/ClaudeEmailTasks"      # the name macOS shows in its permission dialogs and in System Settings
LAUNCHER_SRC="$REPO/bots/task_mac_launcher.c"
SWITCH_NOTE="$STATE_DIR/switch-on-when-ready"   # task_mac.SWITCH_NOTE: the runner switches the hand-over on after its first completed run

handover() { gh variable get TASK_MAC_ENABLED --repo "$GH_REPO" 2>/dev/null || echo "(not set)"; }

if [[ "${1:-}" == "--status" ]]; then
  if launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; then echo "Job: loaded ($LABEL)"; else echo "Job: NOT loaded"; fi
  if [[ -x "$LAUNCHER" ]]; then echo "Launcher: built ($LAUNCHER)"; else echo "Launcher: NOT built"; fi
  echo "Hand-over switch (TASK_MAC_ENABLED): $(handover)"
  if [[ -f "$SWITCH_NOTE" ]]; then echo "The job is waiting for the macOS questions on the screen (click Allow); the hand-over switches on by itself after its first completed run."; fi
  if [[ -f "$BEAT" ]]; then echo "Last run that reached Gmail: $(cat "$BEAT")"; else echo "Last run that reached Gmail: never"; fi
  (cd "$REPO" && "$PY" task_mac.py --dry-run) || true
  if [[ -f "$LOG" ]]; then echo "Last log lines ($LOG):"; tail -5 "$LOG"; fi
  exit 0
fi

if [[ "${1:-}" == "--remove" ]]; then
  # Off first, so the cloud bot stops handing over before the Mac stops listening.
  gh variable set TASK_MAC_ENABLED --body 0 --repo "$GH_REPO"
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST" "$SWITCH_NOTE"
  echo "Removed $LABEL and switched the hand-over off. Emails already labelled \"Claude tasks/For Mac\" stay untouched."
  exit 0
fi

launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
rm -f "$SWITCH_NOTE"

# macOS judges a background job's right to read ~/Documents and ~/Downloads by the program launchd
# starts. Apple's python (the Granola job's way) does not pass its permission on to Claude Code, which
# macOS then asks about again after every Claude Code update (bots/task_mac_launcher.c has the
# measurements). So the job starts a small program of ours, which starts python: everything below it,
# Claude Code included, is judged as "ClaudeEmailTasks", asked about once. Built only when missing or
# when its source changed, because a rebuilt binary is a new program to macOS, which asks again.
mkdir -p "$HOME/Library/LaunchAgents" "$STATE_DIR"
if [[ ! -x "$LAUNCHER" || "$LAUNCHER_SRC" -nt "$LAUNCHER" ]]; then
  cc -O2 -o "$LAUNCHER" "$LAUNCHER_SRC"
fi
cat > "$PLIST" <<PLIST_EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$LAUNCHER</string>
    <string>$PY</string>
    <string>$REPO/task_mac.py</string>
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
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

# Then the background job itself: it writes a heartbeat once it has run, looked into the folders
# tasks use and reached Gmail. On the first install macOS stops it at each folder until its question
# is answered on screen.
first_run_waiting() { [[ "$(launchctl print "$DOMAIN/$LABEL" 2>/dev/null)" == *"last exit code = (never exited)"* ]]; }
rm -f "$BEAT"
launchctl bootstrap "$DOMAIN" "$PLIST"
echo "Waiting for the background job's first run (up to 3 minutes)."
echo "If macOS asks whether \"ClaudeEmailTasks\" may access files in your Documents folder, and then your Downloads folder: click Allow on both."
for _ in $(seq 1 90); do
  [[ -f "$BEAT" ]] && break
  sleep 2
done
if [[ ! -f "$BEAT" ]] && first_run_waiting; then
  # Nobody has answered macOS yet. A timer is the wrong tool for a click: the job stays installed and
  # paused on the question, and the runner switches the hand-over on itself once a run gets through.
  if [[ "$(handover)" == "1" ]]; then gh variable set TASK_MAC_ENABLED --body 0 --repo "$GH_REPO"; fi
  printf '%s\n' "$GH_REPO" > "$SWITCH_NOTE"
  echo "Installed, but PAUSED: macOS is asking on the screen whether \"ClaudeEmailTasks\" may access files in your Documents folder (then your Downloads folder)."
  echo "Click Allow on both whenever you are at the Mac. About a minute later the hand-over switches on by itself and an email tells you so."
  echo "Check: bash bots/install_task_mac.sh --status    Undo: bash bots/install_task_mac.sh --remove"
  exit 0
fi
if [[ ! -f "$BEAT" ]]; then
  if [[ "$(handover)" == "1" ]]; then gh variable set TASK_MAC_ENABLED --body 0 --repo "$GH_REPO"; fi
  launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true
  rm -f "$PLIST"
  echo "The background job did not complete a run in time, so the job was removed and the hand-over is off."
  if [[ -f "$LOG" ]]; then echo "Its log ($LOG) ends with:"; tail -5 "$LOG"; fi
  echo "If someone clicked Don't Allow: System Settings > Privacy & Security > Files and Folders > ClaudeEmailTasks, switch both folders on, then run this again."
  exit 1
fi

gh variable set TASK_MAC_ENABLED --body 1 --repo "$GH_REPO"
echo "Installed $LABEL (every minute while the Mac is awake) and switched the hand-over on."
echo "Try it: email your +claude address an instruction that starts with the word mac."
echo "Log: tail -f \"$LOG\"    Stop: bash bots/install_task_mac.sh --remove"
