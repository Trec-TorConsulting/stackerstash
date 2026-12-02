"""Branch-coverage tests for config.* helpers (settings, logging filters, safe_http)."""

from __future__ import annotations

import importlib
import logging
import socket

import pytest

from config.logging_filters import SecretRedactionFilter
from config.safe_http import validate_and_resolve_host


def test_settings_optional_sslmode_and_blank_jwt_entries(monkeypatch):
    import config.settings as settings_mod

    try:
        monkeypatch.setenv("DJANGO_DEBUG", "true")
        monkeypatch.setenv("DATABASE_URL", "postgres://u:p@localhost:5432/db")
        monkeypatch.setenv("DB_SSLMODE", "")
        monkeypatch.setenv("JWT_SIGNING_KEYS", "k1:secret1, ,secret2")
        importlib.reload(settings_mod)
        assert "OPTIONS" not in settings_mod.DATABASES["default"]
        assert [kid for kid, _ in settings_mod.JWT_SIGNING_KEYS] == ["k1", "k2"]
    finally:
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("DB_SSLMODE", raising=False)
        monkeypatch.delenv("JWT_SIGNING_KEYS", raising=False)
        importlib.reload(settings_mod)


def test_secret_redaction_filter_non_string_message_and_unusual_args():
    flt = SecretRedactionFilter()
    rec = logging.LogRecord("t", logging.INFO, __file__, 1, ValueError("boom"), None, None)
    assert flt.filter(rec) is True
    assert isinstance(rec.msg, ValueError)

    rec = logging.LogRecord("t", logging.INFO, __file__, 1, "msg %s", ("x",), None)
    rec.args = ["not", "a", "tuple"]  # lists are neither dict nor tuple -> left untouched
    assert flt.filter(rec) is True
    assert rec.args == ["not", "a", "tuple"]


def test_validate_and_resolve_host_skips_additional_public_addresses(monkeypatch):
    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, **kw: [
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port)),
            (socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.15", port)),
        ],
    )
    assert validate_and_resolve_host("multi.example.com", 443) == "93.184.215.14"


@pytest.mark.parametrize("url", ["http://8.8.8.8:11434"])
def test_validate_ollama_url_accepts_public_ip_literal(url):
    from apps.accounts.models import validate_ollama_url

    assert validate_ollama_url(url) == url
