#!/bin/sh
# Substitute optional MEDIA_IMG_ORIGINS into the document CSP img-src list.
# Empty MEDIA_IMG_ORIGINS leaves img-src as "'self' data: blob:" only.
set -eu

SRC="/etc/nginx/snippets/security-headers.conf"
TMP="${SRC}.tmp"

# Normalize extra origins: trim, collapse whitespace to single spaces.
ORIGINS=$(printf '%s' "${MEDIA_IMG_ORIGINS:-}" | tr '\n\t' '  ' | sed 's/  */ /g; s/^ *//; s/ *$//')

# envsubst is not in the unprivileged nginx image; use sed with a safe delimiter.
# Replace the placeholder (and the preceding space when origins are empty) so
# empty MEDIA_IMG_ORIGINS yields: img-src 'self' data: blob:;
if [ -z "${ORIGINS}" ]; then
  sed "s| data: blob: \${MEDIA_IMG_ORIGINS}| data: blob:|g; s|\${MEDIA_IMG_ORIGINS}||g" "${SRC}" > "${TMP}"
else
  # Keep a leading space before extra origins.
  sed "s|\${MEDIA_IMG_ORIGINS}|${ORIGINS}|g" "${SRC}" > "${TMP}"
fi
cat "${TMP}" > "${SRC}"
rm -f "${TMP}"
