#!/usr/bin/env bash
# Install the staged StackersStash.app (Hermes bundle from main) onto a CoreDevice iPhone.
# Usage: mobile/scripts/install-staged-ios.sh [UDID]
# Default UDID is the last known Tobey iPhone from guided-capture device work.
set -euo pipefail

APP="${STACKERS_STAGED_APP:-/tmp/StackersStash.app}"
UDID="${1:-${STACKERS_IOS_UDID:-00008160-00141CA01480000A}}"
BUNDLE_ID="com.stackerstash.mobile"
MAX_WAIT_SECS="${STACKERS_DEVICE_WAIT_SECS:-60}"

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

install_via_lockdown() {
  if ! command -v ideviceinstaller >/dev/null 2>&1; then
    echo "ideviceinstaller not found (brew install libimobiledevice ideviceinstaller)" >&2
    return 1
  fi
  if command -v idevice_id >/dev/null 2>&1 && ! idevice_id -l 2>/dev/null | grep -q "$UDID"; then
    echo "No USB device found for $UDID — plug the iPhone in via USB, unlock it (or open Xcode → Window → Devices and Simulators to refresh Wi-Fi tunnel), then re-run: make ios-install (or mobile/scripts/install-staged-ios.sh)" >&2
    return 1
  fi
  if ! idevicepair validate -u "$UDID" >/dev/null 2>&1; then
    echo "lockdown not paired for $UDID — unlock phone, USB, Trust, then: idevicepair pair" >&2
    return 1
  fi
  echo "installing via lockdown (ideviceinstaller) → $UDID"
  ideviceinstaller -u "$UDID" install "$APP"
  if command -v idevicedebug >/dev/null 2>&1; then
    idevicedebug -u "$UDID" run "$BUNDLE_ID" >/tmp/idevicedebug.log 2>&1 &
    disown || true
  fi
  echo "INSTALL_OK (lockdown)"
}

echo "waiting up to ${MAX_WAIT_SECS}s for CoreDevice (UDID=$UDID)…"
deadline=$((SECONDS + MAX_WAIT_SECS))
: >/tmp/devicectl.out
: >/tmp/devicectl.err
while (( SECONDS < deadline )); do
  if run_devicectl list devices 2>/tmp/devicectl.err | tee /tmp/devicectl.out | grep -q "$UDID"; then
    break
  fi
  if grep -q "Timed out waiting for CoreDeviceService" /tmp/devicectl.err 2>/dev/null; then
    pkill -f CoreDeviceService 2>/dev/null || true
    sleep 5
    continue
  fi
  sleep 3
done

if grep -q "$UDID" /tmp/devicectl.out 2>/dev/null; then
  INSTALL_LOG="/tmp/devicectl-install.log"
  : >"$INSTALL_LOG"
  echo "installing $APP → $UDID (devicectl)"
  if run_devicectl device install app --device "$UDID" "$APP" 2>&1 | tee "$INSTALL_LOG"; then
    echo "launching $BUNDLE_ID"
    run_devicectl device process launch --device "$UDID" "$BUNDLE_ID" || true
    echo "INSTALL_OK"
    exit 0
  fi
  if grep -qE "Failed to allocate RSD device|0xE8000003|CoreDeviceError" "$INSTALL_LOG" 2>/dev/null; then
    echo "CoreDevice RSD tunnel looks stale — restarting CoreDeviceService and retrying once…"
    pkill -f CoreDeviceService 2>/dev/null || true
    sleep 5
    retry_deadline=$((SECONDS + 30))
    while (( SECONDS < retry_deadline )); do
      if run_devicectl list devices 2>/dev/null | tee /tmp/devicectl.out | grep -q "$UDID"; then
        break
      fi
      sleep 3
    done
    if grep -q "$UDID" /tmp/devicectl.out 2>/dev/null; then
      if run_devicectl device install app --device "$UDID" "$APP" 2>&1 | tee "$INSTALL_LOG"; then
        echo "launching $BUNDLE_ID"
        run_devicectl device process launch --device "$UDID" "$BUNDLE_ID" || true
        echo "INSTALL_OK"
        exit 0
      fi
    fi
  fi
  echo "devicectl install failed — falling back to lockdown install (USB)"
  install_via_lockdown
  exit 0
fi

echo "CoreDevice does not see $UDID — falling back to lockdown install"
install_via_lockdown

