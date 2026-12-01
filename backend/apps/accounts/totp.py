from __future__ import annotations

import base64
import hashlib
import hmac
import secrets
import struct
import time
from urllib.parse import quote


def generate_totp_secret() -> str:
    """Generate a random 20-byte base32-encoded TOTP seed."""
    return base64.b32encode(secrets.token_bytes(20)).decode("ascii").rstrip("=")


def _totp_at(secret_b32: str, counter: int, digits: int = 6) -> str:
    padded = secret_b32.strip().upper()
    rem = len(padded) % 8
    if rem:
        padded += "=" * (8 - rem)
    key = base64.b32decode(padded, casefold=True)
    msg = struct.pack(">Q", counter)
    digest = hmac.new(key, msg, hashlib.sha1).digest()
    offset = digest[-1] & 0x0F
    code_int = struct.unpack(">I", digest[offset : offset + 4])[0] & 0x7FFFFFFF
    return str(code_int % (10**digits)).zfill(digits)


def verify_totp_code(secret_b32: str, code: str, *, now: int | None = None, window: int = 1) -> bool:
    """Verify a 6-digit RFC 6238 TOTP code within +/- window 30s steps."""
    cleaned = (code or "").strip().replace(" ", "")
    if not cleaned.isdigit() or len(cleaned) != 6:
        return False
    ts = int(now if now is not None else time.time())
    step = ts // 30
    for delta in range(-window, window + 1):
        try:
            expected = _totp_at(secret_b32, step + delta)
        except Exception:
            return False
        if hmac.compare_digest(cleaned, expected):
            return True
    return False


def build_otpauth_uri(email: str, secret_b32: str, issuer: str = "Stacker Stash") -> str:
    """Return an otpauth:// URI for authenticator app QR enrollment."""
    label = quote(f"{issuer}:{email}")
    return f"otpauth://totp/{label}?secret={secret_b32}&issuer={quote(issuer)}&digits=6&period=30"


def generate_recovery_codes(count: int = 8) -> list[str]:
    """Generate human-readable single-use MFA recovery codes."""
    codes: list[str] = []
    for _ in range(count):
        raw = secrets.token_hex(5).upper()
        codes.append(f"{raw[:5]}-{raw[5:]}")
    return codes


def hash_token(raw_token: str) -> str:
    """Return a SHA-256 hex digest for storing opaque tokens/recovery codes at rest."""
    return hashlib.sha256((raw_token or "").strip().encode("utf-8")).hexdigest()
