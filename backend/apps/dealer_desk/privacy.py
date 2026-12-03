"""Private encrypted blob storage and AAMVA 2D driver's-license parsing for seller ID capture.

Seller ID photos, signatures and resale-certificate scans are stored encrypted at rest under an
unguessable path and are NEVER exposed through the signed public media route; they are only
streamed (decrypted) by authenticated OWNER/EDITOR endpoints that write an audit log entry.
"""

from __future__ import annotations

import re
import uuid
from datetime import date

from django.core.files.base import ContentFile
from django.core.files.storage import default_storage

from apps.accounts.crypto import decrypt_bytes, encrypt_bytes

MAX_PRIVATE_BLOB_BYTES = 10 * 1024 * 1024
_ALLOWED_EXT = {"jpg", "jpeg", "png", "webp", "heic", "pdf"}

# AAMVA data-element IDs we retain (never the full license number).
_AAMVA_FIELDS = {
    "DCS": "last_name",
    "DAC": "first_name",
    "DBB": "date_of_birth",
    "DBA": "expiry",
    "DAJ": "state",
    "DAQ": "license_number",
    "DAG": "street",
    "DAI": "city",
    "DAK": "postal_code",
}


def store_private_blob(workspace_id, raw: bytes, ext: str, *, kind: str) -> str:
    """Encrypt and persist `raw`; returns the storage-relative path (never publicly signed)."""
    clean_ext = (ext or "bin").lower().lstrip(".")
    if clean_ext not in _ALLOWED_EXT:
        clean_ext = "bin"
    path = f"workspaces/{workspace_id}/dealer-private/{kind}/{uuid.uuid4().hex}.{clean_ext}.enc"
    default_storage.save(path, ContentFile(encrypt_bytes(raw)))
    return path


def read_private_blob(path: str) -> bytes:
    with default_storage.open(path, "rb") as fh:
        return decrypt_bytes(fh.read())


def delete_private_blob(path: str) -> None:
    if path and default_storage.exists(path):
        default_storage.delete(path)


def content_type_for(path: str) -> str:
    stem = path[:-4] if path.endswith(".enc") else path
    ext = stem.rsplit(".", 1)[-1].lower()
    return {
        "jpg": "image/jpeg",
        "jpeg": "image/jpeg",
        "png": "image/png",
        "webp": "image/webp",
        "heic": "image/heic",
        "pdf": "application/pdf",
    }.get(ext, "application/octet-stream")


def _parse_aamva_date(raw: str) -> str:
    digits = re.sub(r"\D", "", raw)
    if len(digits) != 8:
        return ""
    # US jurisdictions use MMDDCCYY; Canadian use CCYYMMDD.
    for y, m, d in ((digits[4:], digits[:2], digits[2:4]), (digits[:4], digits[4:6], digits[6:])):
        try:
            return date(int(y), int(m), int(d)).isoformat()
        except ValueError:
            continue
    return ""


def parse_aamva_barcode(raw: str) -> dict[str, str]:
    """Parse the PDF417 payload of a US/Canada driver's license into non-sensitive metadata.

    Only the last four characters of the license number are retained (`dl_number_last4`).
    Returns `{}` when the payload carries no recognizable AAMVA elements.
    """
    if not raw or len(raw) > 4000:
        return {}
    out: dict[str, str] = {}
    pattern = re.compile("(" + "|".join(_AAMVA_FIELDS) + ")(.*)$")
    for line in re.split(r"[\r\n\x1e]+", raw):
        # The subfile header precedes the first element on the same line (e.g. "...DLDAQ123...").
        m = pattern.search(line.strip())
        if m:
            out.setdefault(_AAMVA_FIELDS[m.group(1)], m.group(2).strip())
    if not out:
        return {}
    meta: dict[str, str] = {}
    if out.get("first_name") or out.get("last_name"):
        meta["name"] = f"{out.get('first_name', '').title()} {out.get('last_name', '').title()}".strip()
    for key in ("state", "city", "postal_code", "street"):
        if out.get(key):
            meta[key] = out[key]
    for key in ("date_of_birth", "expiry"):
        parsed = _parse_aamva_date(out.get(key, ""))
        if parsed:
            meta[key] = parsed
    if out.get("license_number"):
        meta["dl_number_last4"] = re.sub(r"\s", "", out["license_number"])[-4:]
    return meta
