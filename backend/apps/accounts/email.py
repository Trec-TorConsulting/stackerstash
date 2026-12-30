"""Centralized transactional email rendering and delivery via Resend (HTTPS API)."""

from __future__ import annotations

import logging
import re
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any
from urllib.parse import urlparse

import httpx
from django.conf import settings
from django.template.loader import render_to_string
from django.utils import timezone

from .platform_settings import get_platform_setting

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"
DEFAULT_FROM_EMAIL = "Stacker Stash <noreply@stackerstash.com>"
DEFAULT_REPLY_TO = "noreply@stackerstash.com"

_HEADER_CTRL_RE = re.compile(r"[\r\n\t]+")
_MULTI_BLANK_RE = re.compile(r"\n{3,}")

_ROLE_LABELS = {
    "OWNER": "Owner",
    "ADMIN": "Admin",
    "EDITOR": "Editor (can add and edit items)",
    "VIEWER": "Viewer (read-only access)",
}


def _app_base_url() -> str:
    return (get_platform_setting("APP_BASE_URL", "https://stackerstash.com") or "https://stackerstash.com").rstrip("/")


def _default_reply_to() -> str:
    return (get_platform_setting("EMAIL_REPLY_TO", DEFAULT_REPLY_TO) or DEFAULT_REPLY_TO).strip()


def _clean_header_value(value: str, max_len: int = 200) -> str:
    """Collapse control characters/newlines in email headers to prevent header injection."""
    cleaned = _HEADER_CTRL_RE.sub(" ", str(value or "")).strip()
    if len(cleaned) > max_len:
        return cleaned[:max_len].rstrip()
    return cleaned


def _safe_http_url(url: str) -> str:
    """Allow only http/https URLs with a non-empty host for external links."""
    raw = str(url or "").strip()
    if not raw:
        return ""
    parsed = urlparse(raw)
    if parsed.scheme.lower() in {"http", "https"} and parsed.netloc:
        return raw
    return ""


def _format_utc_datetime(dt: Any) -> str:
    if isinstance(dt, datetime):
        if timezone.is_aware(dt):
            dt_utc = dt.astimezone(UTC)
        else:
            dt_utc = dt.replace(tzinfo=UTC)
        return dt_utc.strftime("%B %d, %Y at %H:%M UTC")
    return str(dt or "")


def build_verify_email_url(raw_token: str) -> str:
    return f"{_app_base_url()}/verify-email?token={raw_token}"


def build_reset_password_url(raw_token: str) -> str:
    return f"{_app_base_url()}/reset-password?token={raw_token}"


def build_invite_url(raw_token: str) -> str:
    return f"{_app_base_url()}/invite/{raw_token}"


def render_email(template_name: str, context: dict[str, Any]) -> tuple[str, str]:
    """Render matching HTML and plain-text email templates with Stacker Stash branding."""
    base_url = _app_base_url()
    merged: dict[str, Any] = {
        "app_base_url": base_url,
        "brand_name": "Stacker Stash",
        "brand_tagline": "Precious Metals & Numismatics Vault",
        "logo_url": f"{base_url}/icon-192.png",
        "reply_to": _default_reply_to(),
        "privacy_url": f"{base_url}/privacy",
        "terms_url": f"{base_url}/terms",
        "current_year": timezone.now().year,
        "accent_color": "#f59e0b",
        "badge_bg": "#451a03",
        "badge_border": "#92400e",
        "badge_color": "#fbbf24",
    }
    merged.update(context)
    html_body = render_to_string(f"emails/{template_name}.html", merged)
    text_raw = render_to_string(f"emails/{template_name}.txt", merged)
    text_body = _MULTI_BLANK_RE.sub("\n\n", text_raw.strip()) + "\n"
    return html_body, text_body


def send_email(
    *,
    to: str,
    subject: str,
    html: str,
    text: str,
    reply_to: str | None = None,
) -> bool:
    """
    Send one transactional email through Resend.

    Returns True when Resend accepts the message. Missing API key is a no-op in
    DEBUG (logged); in production it logs an error and returns False without raising.
    Transport/API failures are logged and return False so auth flows stay available.
    """
    clean_subject = _clean_header_value(subject, max_len=250)
    api_key = get_platform_setting("RESEND_API_KEY", "").strip()
    from_addr = (get_platform_setting("EMAIL_FROM", DEFAULT_FROM_EMAIL) or DEFAULT_FROM_EMAIL).strip()
    effective_reply_to = (
        _clean_header_value(reply_to, max_len=254)
        if reply_to is not None
        else _clean_header_value(_default_reply_to(), max_len=254)
    )
    if not api_key:
        msg = "RESEND_API_KEY is not configured; skipping email send to %s (%s)"
        if getattr(settings, "DEBUG", False):
            logger.info(msg, to, clean_subject)
        else:
            logger.error(msg, to, clean_subject)
        return False

    payload: dict[str, Any] = {
        "from": from_addr,
        "to": [to],
        "subject": clean_subject,
        "html": html,
        "text": text,
    }
    if effective_reply_to:
        payload["reply_to"] = effective_reply_to

    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(
                RESEND_API_URL,
                headers={
                    "Authorization": f"Bearer {api_key}",
                    "Content-Type": "application/json",
                },
                json=payload,
            )
        if resp.status_code >= 400:
            logger.error(
                "Resend send failed status=%s to=%s subject=%s body=%s",
                resp.status_code,
                to,
                clean_subject,
                resp.text[:500],
            )
            return False
        return True
    except Exception:
        logger.exception("Resend send raised for to=%s subject=%s", to, clean_subject)
        return False


def _dispatch(
    template_name: str,
    *,
    to: str,
    subject: str,
    context: dict[str, Any],
    _sender: Callable[..., bool] | None = None,
) -> bool:
    html_body, text_body = render_email(template_name, context)
    sender = _sender or send_email
    return sender(to=to, subject=_clean_header_value(subject, max_len=250), html=html_body, text=text_body)


def send_verification_email(
    *,
    to: str,
    raw_token: str,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    link = build_verify_email_url(raw_token)
    return _dispatch(
        "verify_email",
        to=to,
        subject="Verify your Stacker Stash email",
        context={
            "preheader": "Confirm your email address to activate your Stacker Stash vault.",
            "badge_label": "Account Verification",
            "verify_url": link,
        },
        _sender=_sender,
    )


def send_password_reset_email(
    *,
    to: str,
    raw_token: str,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    link = build_reset_password_url(raw_token)
    return _dispatch(
        "password_reset",
        to=to,
        subject="Reset your Stacker Stash password",
        context={
            "preheader": "Use this link within 20 minutes to reset your Stacker Stash password.",
            "badge_label": "Security",
            "reset_url": link,
        },
        _sender=_sender,
    )


def send_workspace_invite_email(
    *,
    to: str,
    raw_token: str,
    workspace_name: str,
    invited_by_email: str,
    role: str,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    link = build_invite_url(raw_token)
    clean_ws = _clean_header_value(workspace_name, 100)
    role_key = str(role or "").strip().upper()
    role_label = _ROLE_LABELS.get(role_key, role)
    return _dispatch(
        "workspace_invite",
        to=to,
        subject=f"You're invited to {clean_ws} on Stacker Stash",
        context={
            "preheader": f"{invited_by_email} invited you to collaborate on {workspace_name}.",
            "badge_label": "Vault Invitation",
            "workspace_name": workspace_name,
            "invited_by_email": invited_by_email,
            "role": role,
            "role_label": role_label,
            "invite_url": link,
        },
        _sender=_sender,
    )


def send_newsletter_confirm_email(
    *,
    to: str,
    confirm_url: str,
    unsubscribe_url: str,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    safe_confirm = _safe_http_url(confirm_url)
    safe_unsub = _safe_http_url(unsubscribe_url)
    return _dispatch(
        "newsletter_confirm",
        to=to,
        subject="Confirm your Stacker Stash newsletter subscription",
        context={
            "preheader": "One click to confirm your Stacker Stash newsletter updates.",
            "badge_label": "Newsletter",
            "confirm_url": safe_confirm,
            "unsubscribe_url": safe_unsub,
        },
        _sender=_sender,
    )


def send_product_feedback_email(
    *,
    to: str,
    user_email: str,
    reply_email: str,
    route: str,
    message: str,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    clean_route = _clean_header_value(route or "App", 120)
    return _dispatch(
        "product_feedback",
        to=to,
        subject=f"[Stacker Stash Feedback] {clean_route}",
        context={
            "preheader": f"New product feedback submitted from {route or '/'} by {user_email}.",
            "badge_label": "Product Feedback",
            "accent_color": "#0ea5e9",
            "badge_bg": "#0c4a6e",
            "badge_border": "#0369a1",
            "badge_color": "#7dd3fc",
            "user_email": user_email,
            "reply_email": reply_email,
            "route": route or "/",
            "message": message,
        },
        _sender=_sender,
    )


def send_price_alert_email(
    *,
    to: str,
    title: str,
    body: str,
    metric_label: str,
    operator_label: str,
    observed_value: str,
    threshold_value: str,
    unit: str = "",
    _sender: Callable[..., bool] | None = None,
) -> bool:
    base_url = _app_base_url()
    return _dispatch(
        "price_alert",
        to=to,
        subject=_clean_header_value(title, 180),
        context={
            "preheader": body,
            "badge_label": "Market Alert",
            "title": title,
            "body": body,
            "metric_label": metric_label,
            "operator_label": operator_label,
            "observed_value": observed_value,
            "threshold_value": threshold_value,
            "unit": unit,
            "alerts_url": f"{base_url}/alerts",
        },
        _sender=_sender,
    )


def send_wantlist_match_email(
    *,
    to: str,
    title_query: str,
    listing_title: str,
    match_price: str,
    target_price: str,
    listing_url: str,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    base_url = _app_base_url()
    safe_listing_url = _safe_http_url(listing_url)
    clean_query = _clean_header_value(title_query, 120)
    return _dispatch(
        "wantlist_match",
        to=to,
        subject=f"Want-list hit: {clean_query} at ${match_price}",
        context={
            "preheader": f"{listing_title} listed at ${match_price} (target: ${target_price}).",
            "badge_label": "Want-List Hit",
            "accent_color": "#10b981",
            "badge_bg": "#064e3b",
            "badge_border": "#047857",
            "badge_color": "#6ee7b7",
            "title_query": title_query,
            "listing_title": listing_title,
            "match_price": match_price,
            "target_price": target_price,
            "listing_url": safe_listing_url,
            "wantlist_url": f"{base_url}/wantlist",
        },
        _sender=_sender,
    )


def send_showcase_inquiry_email(
    *,
    to: str,
    showcase_title: str,
    showcase_slug: str,
    sender_name: str,
    sender_email: str,
    message: str,
    item_title: str = "",
    _sender: Callable[..., bool] | None = None,
) -> bool:
    base_url = _app_base_url()
    clean_title = _clean_header_value(showcase_title, 100)
    showcase_url = f"{base_url}/s/{showcase_slug}"
    return _dispatch(
        "showcase_inquiry",
        to=to,
        subject=f"Showcase inquiry: {clean_title}",
        context={
            "preheader": f"{sender_name} sent an inquiry about your showcase {showcase_title}.",
            "badge_label": "Showcase Inquiry",
            "showcase_title": showcase_title,
            "showcase_url": showcase_url,
            "sender_name": sender_name,
            "sender_email": sender_email,
            "item_title": item_title,
            "message": message,
        },
        _sender=_sender,
    )


def send_dealer_alert_digest_email(
    *,
    to: str,
    workspace_name: str,
    alerts: list[dict[str, Any]],
    _sender: Callable[..., bool] | None = None,
) -> bool:
    base_url = _app_base_url()
    normalized_alerts = [
        {
            "code": str(a.get("code") or "ALERT"),
            "severity": str(a.get("severity") or "medium").lower(),
            "message": str(a.get("message") or ""),
        }
        for a in alerts
    ]
    count = len(normalized_alerts)
    return _dispatch(
        "dealer_alert_digest",
        to=to,
        subject=f"Stacker Stash Dealer Desk: {count} item(s) need attention",
        context={
            "preheader": f"{count} Dealer Desk alert(s) require attention in {workspace_name}.",
            "badge_label": "Dealer Desk Digest",
            "workspace_name": workspace_name,
            "alert_count": count,
            "alerts": normalized_alerts,
            "dealer_url": f"{base_url}/dealer",
        },
        _sender=_sender,
    )


def send_emergency_access_requested_email(
    *,
    to: str,
    workspace_name: str,
    beneficiary_name: str,
    beneficiary_email: str,
    expires_at: Any,
    waiting_period_days: int,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    base_url = _app_base_url()
    expires_display = _format_utc_datetime(expires_at)
    return _dispatch(
        "emergency_access_requested",
        to=to,
        subject="Action required: Emergency vault access requested",
        context={
            "preheader": f"{beneficiary_name} requested emergency access to {workspace_name}. Reject before {expires_display}.",
            "badge_label": "Urgent Security",
            "accent_color": "#f43f5e",
            "badge_bg": "#4c0519",
            "badge_border": "#be123c",
            "badge_color": "#fda4af",
            "workspace_name": workspace_name,
            "beneficiary_name": beneficiary_name,
            "beneficiary_email": beneficiary_email,
            "waiting_period_days": waiting_period_days,
            "expires_display": expires_display,
            "emergency_url": f"{base_url}/emergency",
        },
        _sender=_sender,
    )


def send_emergency_access_midpoint_email(
    *,
    to: str,
    workspace_name: str,
    beneficiary_name: str,
    beneficiary_email: str,
    expires_at: Any,
    _sender: Callable[..., bool] | None = None,
) -> bool:
    base_url = _app_base_url()
    expires_display = _format_utc_datetime(expires_at)
    return _dispatch(
        "emergency_access_midpoint",
        to=to,
        subject="Reminder: Emergency vault access request halfway to auto-grant",
        context={
            "preheader": f"Reminder: emergency access for {workspace_name} auto-grants on {expires_display} unless rejected.",
            "badge_label": "Urgent Reminder",
            "accent_color": "#f43f5e",
            "badge_bg": "#4c0519",
            "badge_border": "#be123c",
            "badge_color": "#fda4af",
            "workspace_name": workspace_name,
            "beneficiary_name": beneficiary_name,
            "beneficiary_email": beneficiary_email,
            "expires_display": expires_display,
            "emergency_url": f"{base_url}/emergency",
        },
        _sender=_sender,
    )
