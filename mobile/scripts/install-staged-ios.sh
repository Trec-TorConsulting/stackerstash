#!/usr/bin/env bash
# Install the staged StackersStash.app (Hermes bundle from main) onto a CoreDevice iPhone.
# Usage: mobile/scripts/install-staged-ios.sh [UDID]
# Default UDID is the last known Tobey iPhone from guided-capture device work.
set -euo pipefail

APP="${STACKERS_STAGED_APP:-/tmp/StackersStash.app}"
UDID="${1:-${STACKERS_IOS_UDID:-00008120-001831A621EB401E}}"
BUNDLE_ID="com.stackerstash.mobile"
MAX_WAIT_SECS="${STACKERS_DEVICE_WAIT_SECS:-300}"

if [[ ! -d "$APP" ]]; then
  echo "missing staged app: $APP" >&2
  exit 1
fi
if [[ ! -f "$APP/main.jsbundle" ]]; then
  echo "missing Hermes bundle at $APP/main.jsbundle — run: cd mobile && npx expo export -p ios" >&2
  exit 1
fi

# Cursor/agent shells often lack the Aqua CoreDevice session; prefer launchctl asuser.
UIDN="$(id -u)"
run_devicectl() {
  if launchctl asuser "$UIDN" /usr/bin/true 2>/dev/null; then
    launchctl asuser "$UIDN" /usr/bin/xcrun devicectl "$@"
  else
    xcrun devicectl "$@"
  fi
}

echo "waiting up to ${MAX_WAIT_SECS}s for CoreDevice (UDID=$UDID)…"
deadline=$((SECONDS + MAX_WAIT_SECS))
while (( SECONDS < deadline )); do
  if run_devicectl list devices 2>/tmp/devicectl.err | tee /tmp/devicectl.out | grep -q "$UDID"; then
    break
  fi
  if grep -q "Timed out waiting for CoreDeviceService" /tmp/devicectl.err 2>/dev/null; then
    pkill -f CoreDeviceService 2>/dev/null || true
    sleep 15
    continue
  fi
  sleep 5
done

if ! grep -q "$UDID" /tmp/devicectl.out 2>/dev/null; then
  echo "device $UDID not visible to CoreDevice" >&2
  echo "--- last list ---" >&2
  cat /tmp/devicectl.out /tmp/devicectl.err 2>/dev/null >&2 || true
  exit 2
fi

echo "installing $APP → $UDID"
run_devicectl device install app --device "$UDID" "$APP"
echo "launching $BUNDLE_ID (do not open Scan over another app)"
run_devicectl device process launch --device "$UDID" "$BUNDLE_ID" || true
echo "INSTALL_OK"
