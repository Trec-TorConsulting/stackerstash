from __future__ import annotations

import contextvars
import json
import logging
import re
import uuid
from datetime import UTC, datetime

_REQUEST_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("request_id", default="")
_USER_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("user_id", default="")
_WORKSPACE_ID_CTX: contextvars.ContextVar[str] = contextvars.ContextVar("workspace_id", default="")

_SAFE_REQUEST_ID_RE = re.compile(r"^[A-Za-z0-9._-]{1,64}$")


def get_request_id() -> str:
    return _REQUEST_ID_CTX.get()


class CorrelationContextFilter(logging.Filter):
    """Attach request_id, user_id, and workspace_id contextvars to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _REQUEST_ID_CTX.get() or "-"
        record.user_id = _USER_ID_CTX.get() or "-"
        record.workspace_id = _WORKSPACE_ID_CTX.get() or "-"
        return True


class JsonFormatter(logging.Formatter):
    """Structured JSON log formatter compatible with Loki / Kubernetes log shippers."""

    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "request_id": getattr(record, "request_id", "-"),
            "user_id": getattr(record, "user_id", "-"),
            "workspace_id": getattr(record, "workspace_id", "-"),
        }
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


class RequestCorrelationMiddleware:
    """Propagate X-Request-ID and bind request/tenant contextvars for structured logging."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        raw_req_id = (request.META.get("HTTP_X_REQUEST_ID") or "").strip()
        req_id = raw_req_id if _SAFE_REQUEST_ID_RE.match(raw_req_id) else uuid.uuid4().hex
        req_token = _REQUEST_ID_CTX.set(req_id)
        ws_hdr = (request.META.get("HTTP_X_WORKSPACE_ID") or "").strip()[:64]
        ws_token = _WORKSPACE_ID_CTX.set(ws_hdr)
        user_token = _USER_ID_CTX.set("")
        request.request_id = req_id
        try:
            response = self.get_response(request)
            user_obj = getattr(request, "user", None)
            if user_obj is not None and getattr(user_obj, "is_authenticated", False):
                _USER_ID_CTX.set(str(getattr(user_obj, "id", "")))
            response["X-Request-ID"] = req_id
            return response
        finally:
            _REQUEST_ID_CTX.reset(req_token)
            _WORKSPACE_ID_CTX.reset(ws_token)
            _USER_ID_CTX.reset(user_token)
