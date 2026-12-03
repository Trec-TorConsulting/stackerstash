"""Dealer cost cipher: a 10-letter key maps the digits 1..9,0 to letters (mirror: `frontend/src/lib/posCipher.ts`).

`BLACKHORSE` -> B=1 L=2 A=3 C=4 K=5 H=6 O=7 R=8 S=9 E=0, so `$145.00` encodes as `BCK`.
Whole dollars are always emitted; cents are appended after a `.` only when non-zero (`$145.25` -> `BCK.LK`).
"""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation

CIPHER_LENGTH = 10
DEFAULT_COST_CIPHER = "BLACKHORSE"
_DIGITS = "1234567890"


class CipherError(ValueError):
    """Invalid cipher key or un-encodable value."""


def normalize_cipher(cipher: str) -> str:
    """Upper-case and validate a cipher key (exactly 10 unique ASCII letters)."""
    key = (cipher or "").strip().upper()
    if len(key) != CIPHER_LENGTH:
        raise CipherError(f"Cost cipher must be exactly {CIPHER_LENGTH} letters.")
    if not all("A" <= ch <= "Z" for ch in key):
        raise CipherError("Cost cipher may only contain letters A-Z.")
    if len(set(key)) != CIPHER_LENGTH:
        raise CipherError("Cost cipher letters must all be unique.")
    return key


def encode_cost(amount: Decimal | float | int | str | None, cipher: str) -> str:
    """Encode a non-negative cost; returns '' for `None`."""
    if amount is None or amount == "":
        return ""
    key = normalize_cipher(cipher)
    try:
        value = Decimal(str(amount)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
    except (InvalidOperation, ValueError) as exc:
        raise CipherError("Cost must be a number.") from exc
    if value < 0:
        raise CipherError("Cost must be >= 0.")
    mapping = dict(zip(_DIGITS, key, strict=True))
    whole, _, frac = f"{value:.2f}".partition(".")
    out = "".join(mapping[d] for d in whole)
    if frac != "00":
        out += "." + "".join(mapping[d] for d in frac)
    return out


def decode_cost(code: str, cipher: str) -> Decimal:
    """Inverse of `encode_cost` (used by tests / staff tooling)."""
    key = normalize_cipher(cipher)
    reverse = dict(zip(key, _DIGITS, strict=True))
    text = (code or "").strip().upper()
    whole, _, frac = text.partition(".")
    try:
        digits = "".join(reverse[ch] for ch in whole)
        cents = "".join(reverse[ch] for ch in frac) if frac else "00"
    except KeyError as exc:
        raise CipherError("Code contains letters outside the cipher.") from exc
    if not digits or len(cents) != 2:
        raise CipherError("Malformed cost code.")
    return Decimal(f"{digits}.{cents}")
