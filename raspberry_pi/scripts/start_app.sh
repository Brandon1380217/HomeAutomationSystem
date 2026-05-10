#!/bin/bash
#
# start_app.sh - Launcher for the Elderly Home Automation GUI.
#
# Used as the Exec= target of the XDG autostart entry
# (~/.config/autostart/elderly-home.desktop) so the app starts
# automatically when the desktop session begins.
#
# What this script does:
#   1. Resolves the project root regardless of where the script is
#      invoked from (so symlinks / autostart entries with arbitrary
#      working directories still work).
#   2. Activates the virtualenv at <project root>/venv (this matches
#      the layout used elsewhere in the project: `source ../venv/bin/
#      activate` from raspberry_pi/).
#   3. Sleeps briefly so the desktop / display server has time to come
#      up before Tk grabs the screen with -fullscreen on slow boots.
#   4. Launches run_gui_simulation.py and tees stdout/stderr to a log
#      file in the project root (rotates each boot to avoid unbounded
#      growth - keep last 3).
#   5. On unclean exit, waits a few seconds and retries up to 3 times
#      so a one-off crash doesn't leave the Pi without its UI.

set -u

# -----------------------------------------------------------------------------
# Resolve paths. SCRIPT_DIR = .../elderly-home-automation/raspberry_pi/scripts
# PROJECT_ROOT = .../elderly-home-automation
# -----------------------------------------------------------------------------
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
RPI_DIR="$PROJECT_ROOT/raspberry_pi"
VENV_ACTIVATE="$PROJECT_ROOT/venv/bin/activate"
APP_ENTRY="$RPI_DIR/run_gui_simulation.py"

LOG_DIR="$PROJECT_ROOT/logs"
mkdir -p "$LOG_DIR"
LOG_FILE="$LOG_DIR/autostart.log"

# Rotate: keep the previous 3 boots' logs.
if [ -f "$LOG_FILE" ]; then
    mv -f "$LOG_DIR/autostart.log.2" "$LOG_DIR/autostart.log.3" 2>/dev/null || true
    mv -f "$LOG_DIR/autostart.log.1" "$LOG_DIR/autostart.log.2" 2>/dev/null || true
    mv -f "$LOG_FILE" "$LOG_DIR/autostart.log.1" 2>/dev/null || true
fi

# -----------------------------------------------------------------------------
# Helpers
# -----------------------------------------------------------------------------
log() {
    # Timestamped log line, written to both stdout and the log file.
    local msg="[$(date '+%Y-%m-%d %H:%M:%S')] $*"
    echo "$msg"
}

require_file() {
    if [ ! -f "$1" ]; then
        log "ERROR: required file not found: $1"
        log "       Check that the project layout is correct."
        exit 1
    fi
}

# -----------------------------------------------------------------------------
# Main launch sequence (logged to $LOG_FILE)
# -----------------------------------------------------------------------------
exec >>"$LOG_FILE" 2>&1

log "================================================================="
log "Elderly Home Automation - autostart launcher"
log "PROJECT_ROOT = $PROJECT_ROOT"
log "user = $(whoami)   display = ${DISPLAY:-(none)}   wayland = ${WAYLAND_DISPLAY:-(none)}"
log "================================================================="

require_file "$VENV_ACTIVATE"
require_file "$APP_ENTRY"

# Give the desktop / Tk display server a moment to come up. Without
# this the app sometimes launches before the compositor is ready and
# the -fullscreen attribute applies to a half-initialised display.
sleep 5

# shellcheck source=/dev/null
source "$VENV_ACTIVATE"

cd "$RPI_DIR"

MAX_RETRIES=3
attempt=1
while [ $attempt -le $MAX_RETRIES ]; do
    log "Starting run_gui_simulation.py (attempt $attempt/$MAX_RETRIES)"
    python run_gui_simulation.py
    exit_code=$?
    log "run_gui_simulation.py exited with code $exit_code"

    if [ $exit_code -eq 0 ]; then
        log "Clean exit - not retrying."
        break
    fi

    attempt=$((attempt + 1))
    if [ $attempt -le $MAX_RETRIES ]; then
        log "Sleeping 5s before retry..."
        sleep 5
    fi
done

log "Autostart launcher finished."
