#!/usr/bin/env bash
# Capture OpenSpec 4.1 / 4.2 device screenshots via CoreDevice.
# Prerequisites: phone unlocked+trusted; staged app installed (install-staged-ios.sh).
# Usage:
#   mobile/scripts/capture-41-42-screenshots.sh            # list instructions + wait for device
#   mobile/scripts/capture-41-42-screenshots.sh snap 4.1-note-green
#   mobile/scripts/capture-41-42-screenshots.sh snap 4.1-card-green
#   mobile/scripts/capture-41-42-screenshots.sh snap 4.1-coin-green
#   mobile/scripts/capture-41-42-screenshots.sh snap 4.2-review-pre-identify
set -euo pipefail

UDID="${1:-}"
ACTION=""
LABEL=""
if [[ "${1:-}" == "snap" ]]; then
  ACTION=snap
  LABEL="${2:?label required, e.g. 4.1-note-green}"
  UDID="${3:-${STACKERS_IOS_UDID:-00008120-001831A621EB401E}}"
else
  UDID="${1:-${STACKERS_IOS_UDID:-00008120-001831A621EB401E}}"
fi

OUT_DIR="${STACKERS_SCREENSHOT_DIR:-$(cd "$(dirname "$0")/../.." && pwd)/docs/device-verify/ios-4x}"
mkdir -p "$OUT_DIR"

UIDN="$(id -u)"
run_devicectl() {
  if launchctl asuser "$UIDN" /usr/bin/true 2>/dev/null; then
    launchctl asuser "$UIDN" /usr/bin/xcrun devicectl "$@"
  else
    xcrun devicectl "$@"
  fi
}

echo "=== 4.1 / 4.2 capture checklist ==="
echo "1. Run: mobile/scripts/install-staged-ios.sh"
echo "2. On phone: open Scan alone (do not overlay another app)."
echo "3. Auto-Snap ON. Frame note → wait for GREEN corners → snap 4.1-note-green"
echo "4. Frame sports/TCG card → GREEN → snap 4.1-card-green"
echo "5. Frame coin → GREEN → snap 4.1-coin-green (optional but preferred)"
echo "6. Land in Scan Review BEFORE identify finishes → snap 4.2-review-pre-identify"
echo "7. Screenshots land in: $OUT_DIR"
echo

if [[ "$ACTION" != "snap" ]]; then
  echo "waiting for device $UDID…"
  if ! run_devicectl list devices 2>/tmp/devicectl.err | tee /tmp/devicectl.out | grep -q "$UDID"; then
    echo "device not visible yet (CoreDevice / USB)." >&2
    cat /tmp/devicectl.err >&2 || true
    exit 2
  fi
  echo "DEVICE_OK — frame the subject, then re-run with: $0 snap <label>"
  exit 0
fi

ts=$(date +%Y%m%d-%H%M%S)
dest="$OUT_DIR/${LABEL}-${ts}.png"
echo "capturing → $dest"
run_devicectl device capture screenshot --device "$UDID" --destination "$dest"
echo "SHOT_OK $dest"
ls -la "$dest"
