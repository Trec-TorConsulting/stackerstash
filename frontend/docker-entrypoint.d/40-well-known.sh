#!/bin/sh
set -eu

TPL_DIR="/usr/share/nginx/html/.well-known"
OUT_DIR="${WELL_KNOWN_OUT_DIR:-/tmp/well-known}"
mkdir -p "${OUT_DIR}"

AASA_TPL="${TPL_DIR}/apple-app-site-association.template.json"
AASA_OUT="${OUT_DIR}/apple-app-site-association"
ASSET_TPL="${TPL_DIR}/assetlinks.json.template.json"
ASSET_OUT="${OUT_DIR}/assetlinks.json"

if [ -n "${APPLE_TEAM_ID:-}" ] && [ -f "${AASA_TPL}" ]; then
  sed "s|\${APPLE_TEAM_ID}|${APPLE_TEAM_ID}|g" "${AASA_TPL}" > "${AASA_OUT}"
else
  rm -f "${AASA_OUT}"
fi

if [ -n "${ANDROID_CERT_SHA256:-}" ] && [ -f "${ASSET_TPL}" ]; then
  sed "s|\${ANDROID_CERT_SHA256}|${ANDROID_CERT_SHA256}|g" "${ASSET_TPL}" > "${ASSET_OUT}"
else
  rm -f "${ASSET_OUT}"
fi
