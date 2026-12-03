from __future__ import annotations

from cryptography.fernet import Fernet, MultiFernet
from django.conf import settings


def _get_fernet() -> MultiFernet:
    keys = getattr(settings, "FIELD_ENCRYPTION_KEYS", None)
    if not keys:
        keys = [settings.FIELD_ENCRYPTION_KEY]
    return MultiFernet([Fernet(k) for k in keys])


def encrypt_secret(plaintext: str) -> str:
    """Encrypt a sensitive string using the primary configured Fernet key."""
    token = _get_fernet().encrypt(plaintext.encode("utf-8"))
    return token.decode("utf-8")


def decrypt_secret(ciphertext: str) -> str:
    """Decrypt a previously encrypted string across the configured key ring."""
    if not ciphertext:
        return ""
    return _get_fernet().decrypt(ciphertext.encode("utf-8")).decode("utf-8")


def rotate_ciphertext(ciphertext: str) -> str:
    """Re-encrypt an existing ciphertext under the primary Fernet key."""
    if not ciphertext:
        return ""
    return _get_fernet().rotate(ciphertext.encode("utf-8")).decode("utf-8")


def mask_secret(plaintext: str) -> str:
    """Return a non-sensitive masked preview showing only the last 4 chars."""
    stripped = plaintext.strip()
    if len(stripped) <= 4:
        return "••••"
    return f"••••{stripped[-4:]}"


def encrypt_bytes(raw: bytes) -> bytes:
    """Encrypt binary content (e.g. seller ID photos) using the primary Fernet key."""
    return _get_fernet().encrypt(raw)


def decrypt_bytes(token: bytes) -> bytes:
    """Decrypt binary content across the configured key ring."""
    return _get_fernet().decrypt(token)
