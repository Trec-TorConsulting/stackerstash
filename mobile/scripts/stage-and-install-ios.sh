#!/usr/bin/env bash
# Export a Hermes JS bundle, stage a local Xcode Debug .app, resign, and install.
# Does not use Expo cloud / EAS. Requires a prior device build in DerivedData
# (Xcode or: cd mobile && npx expo run:ios --device).
#
# Usage: mobile/scripts/stage-and-install-ios.sh [UDID]
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
MOBILE="$ROOT/mobile"
UDID="${1:-${STACKERS_IOS_UDID:-00008160-00141CA01480000A}}"
STAGED="${STACKERS_STAGED_APP:-/tmp/StackersStash.app}"
IDENTITY="${STACKERS_CODESIGN_IDENTITY:-Apple Development: Tobey Rector (55Q84LLGH8)}"

find_derived_app() {
  local candidates=()
  local p
  while IFS= read -r p; do
    candidates+=("$p")
  done < <(
    find "$HOME/Library/Developer/Xcode/DerivedData" \
      -path '*/Build/Products/Debug-iphoneos/*.app' \
      ! -path '*/Index.noindex/*' \
      \( -name 'StackerStash.app' -o -name 'StackersStash.app' \) \
      2>/dev/null | sort -r
  )
  for p in "${candidates[@]}"; do
    local prov="$p/embedded.mobileprovision"
    [[ -f "$prov" ]] || continue
    codesign -d "$p" >/dev/null 2>&1 || continue
    if security cms -D -i "$prov" 2>/dev/null | grep -q "$UDID"; then
      echo "$p"
      return 0
    fi
  done
  for p in "${candidates[@]}"; do
    codesign -d "$p" >/dev/null 2>&1 || continue
    echo "$p"
    return 0
  done
  return 1
}

SRC="${STACKERS_DERIVED_APP:-}"
if [[ -z "$SRC" ]]; then
  SRC="$(find_derived_app)" || {
    echo "No Debug-iphoneos StackerStash.app in DerivedData. Build once with Xcode or:" >&2
    echo "  cd mobile && npx expo run:ios --device" >&2
    exit 1
  }
fi

echo "source app: $SRC"
echo "target UDID: $UDID"

cd "$MOBILE"
npx expo export -p ios

HBC="$(ls -1 dist/_expo/static/js/ios/*.hbc | head -1)"
[[ -n "$HBC" && -f "$HBC" ]] || {
  echo "missing Hermes export under mobile/dist/_expo/static/js/ios/" >&2
  exit 1
}

rm -rf "$STAGED"
ditto "$SRC" "$STAGED"
rm -f "$STAGED/ip.txt"
cp "$HBC" "$STAGED/main.jsbundle"

SRC_PLIST="$MOBILE/ios/StackerStash/Info.plist"
if [[ -f "$SRC_PLIST" && -f "$STAGED/Info.plist" ]]; then
  SHORT_VER="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleShortVersionString' "$SRC_PLIST" 2>/dev/null || true)"
  BUILD_VER="$(/usr/libexec/PlistBuddy -c 'Print :CFBundleVersion' "$SRC_PLIST" 2>/dev/null || true)"
  [[ -n "$SHORT_VER" ]] && /usr/libexec/PlistBuddy -c "Set :CFBundleShortVersionString $SHORT_VER" "$STAGED/Info.plist"
  [[ -n "$BUILD_VER" ]] && /usr/libexec/PlistBuddy -c "Set :CFBundleVersion $BUILD_VER" "$STAGED/Info.plist"
fi

ENT="/tmp/StackersStash.entitlements"
codesign -d --entitlements :- "$SRC" >"$ENT" 2>/dev/null
codesign --force --deep --sign "$IDENTITY" --entitlements "$ENT" "$STAGED"

export STACKERS_STAGED_APP="$STAGED"
exec "$MOBILE/scripts/install-staged-ios.sh" "$UDID"
