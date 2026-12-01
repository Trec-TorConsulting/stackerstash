from __future__ import annotations

import logging
import re

_REDACT_PATTERNS = (
    (re.compile(r"([?&](?:key|t|api_key|token)=|key%3D)[^&\s\"']+", re.IGNORECASE), r"\1***"),
    (re.compile(r"(Bearer\s+|x-goog-api-key['\"]?\s*[:=]\s*['\"]?)[^\s\"',}]+", re.IGNORECASE), r"\1***"),
    (re.compile(r"\b(AIza[0-9A-Za-z_-]{10,}|gsk_[0-9A-Za-z_-]{10,}|sk-[0-9A-Za-z_-]{10,})\b"), "***"),
)


def redact_secrets(text: str) -> str:
    """Redact API keys, query tokens, and bearer secrets from log strings."""
    cleaned = str(text)
    for pattern, repl in _REDACT_PATTERNS:
        cleaned = pattern.sub(repl, cleaned)
    return cleaned


class SecretRedactionFilter(logging.Filter):
    """Logging filter that scrubs sensitive credentials from log records."""

    def filter(self, record: logging.LogRecord) -> bool:
        if isinstance(record.msg, str):
            record.msg = redact_secrets(record.msg)
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: redact_secrets(v) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    redact_secrets(a) if isinstance(a, str) else a
                    for a in record.args
                )
        return True
