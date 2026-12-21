#!/usr/bin/env bash
# Shared by the installers of the Python jobs that run on Igor's Mac under launchd
# (install_granola_sync.sh, install_folder_backup.sh). Set LABEL and REPO, source this file, then:
#   job_stop                                        unload the job (no error when it is not loaded)
#   job_remove                                      unload it and delete its plist
#   job_write LOG "8:30 12:30" script.py [arg ...]  write the plist: run REPO/script.py at those local times
#   job_start                                       check the plist, load the job and run it once now
#   job_loaded                                      true when launchd has the job
# A run missed while the Mac sleeps fires on wake; one missed while it is switched off does not.
PLIST="$HOME/Library/LaunchAgents/$LABEL.plist"
DOMAIN="gui/$(id -u)"

job_stop() { launchctl bootout "$DOMAIN/$LABEL" 2>/dev/null || true; }

job_remove() {
  job_stop
  rm -f "$PLIST"
}

job_loaded() { launchctl print "$DOMAIN/$LABEL" >/dev/null 2>&1; }

job_write() {
  local log="$1" at="$2" script="$3"
  shift 3
  local times="" t args="" a
  for t in $at; do
    times+="<dict><key>Hour</key><integer>$((10#${t%%:*}))</integer><key>Minute</key><integer>$((10#${t##*:}))</integer></dict>"
  done
  for a in "$@"; do
    args+=$'\n'"    <string>$a</string>"
  done

  # macOS decides whether a background job may read ~/Documents from the program launchd starts.
  # The venv's python is Apple's small launcher (.../bin/python3.9), which macOS identifies by its
  # own path: Full Disk Access granted to "Python" (Python.app) does not cover it, and macOS never
  # prompts for Apple's own binaries (checked in the TCC log, 2026-11-26). So start Python.app's
  # binary directly and tell it which venv to use, exactly as the launcher itself would.
  local py="$REPO/.venv/bin/python" real app_bin program venv_env=""
  real="$("$py" -c 'import os, sys; print(os.path.realpath(sys.executable))')"
  app_bin="$(dirname "$(dirname "$real")")/Resources/Python.app/Contents/MacOS/Python"
  program="$py"
  if [[ -x "$app_bin" ]]; then
    program="$app_bin"
    venv_env="<key>__PYVENV_LAUNCHER__</key><string>$py</string>"
  fi

  mkdir -p "$HOME/Library/LaunchAgents"
  cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key><string>$LABEL</string>
  <key>ProgramArguments</key>
  <array>
    <string>$program</string>
    <string>$REPO/$script</string>$args
  </array>
  <key>WorkingDirectory</key><string>$REPO</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>PATH</key><string>$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:/usr/bin:/bin</string>
    $venv_env
  </dict>
  <key>StartCalendarInterval</key>
  <array>$times</array>
  <key>StandardOutPath</key><string>$log</string>
  <key>StandardErrorPath</key><string>$log</string>
</dict>
</plist>
EOF
}

job_start() {
  plutil -lint "$PLIST" >/dev/null
  launchctl bootstrap "$DOMAIN" "$PLIST"
  launchctl kickstart "$DOMAIN/$LABEL"
}
