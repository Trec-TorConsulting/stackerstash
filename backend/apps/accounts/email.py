"""Transactional email via Resend (HTTPS API)."""

from __future__ import annotations

import logging
from typing import Any

import httpx
from django.conf import settings

logger = logging.getLogger(__name__)

RESEND_API_URL = "https://api.resend.com/emails"


def _app_base_url() -> str:
    return str(getattr(settings, "APP_BASE_URL", "https://stackerstash.com")).rstrip("/")


def build_verify_email_url(raw_token: str) -> str:
    return f"{_app_base_url()}/verify-email?token={raw_token}"


def build_reset_password_url(raw_token: str) -> str:
    return f"{_app_base_url()}/reset-password?token={raw_token}"


def build_invite_url(raw_token: str) -> str:
    return f"{_app_base_url()}/invite/{raw_token}"


def send_email(
    *,
    to: str,
    subject: str,
    html: str,
    text: str,
) -> bool:
    """
    Send one transactional email through Resend.

    Returns True when Resend accepts the message. Missing API key is a no-op in
    DEBUG (logged); in production it logs an error and returns False without raising.
    Transport/API failures are logged and return False so auth flows stay available.
    """
    api_key = str(getattr(settings, "RESEND_API_KEY", "") or "").strip()
    from_addr = str(
        getattr(settings, "EMAIL_FROM", "") or "Stacker Stash <noreply@stackerstash.com>"
    ).strip()
    if not api_key:
        msg = "RESEND_API_KEY is not configured; skipping email send to %s (%s)"
        if getattr(settings, "DEBUG", False):
            logger.info(msg, to, subject)
        else:
            logger.error(msg, to, subject)
        return False

    payload: dict[str, Any] = {
        "from": from_addr,
        "to": [to],
        "subject": subject,
        "html": html,
        "text": text,
    }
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
                subject,
                resp.text[:500],
            )
            return False
        return True
    except Exception:
        logger.exception("Resend send raised for to=%s subject=%s", to, subject)
        return False


def send_verification_email(*, to: str, raw_token: str) -> bool:
    link = build_verify_email_url(raw_token)
    subject = "Verify your Stacker Stash email"
    text = (
        "Welcome to Stacker Stash.\n\n"
        f"Verify your email by opening this link:\n{link}\n\n"
        "This link expires in 24 hours. If you did not create an account, ignore this message."
    )
    html = (
        "<p>Welcome to <strong>Stacker Stash</strong>.</p>"
        f'<p><a href="{link}">Verify your email</a></p>'
        "<p>This link expires in 24 hours. If you did not create an account, ignore this message.</p>"
    )
    return send_email(to=to, subject=subject, html=html, text=text)


def send_password_reset_email(*, to: str, raw_token: str) -> bool:
    link = build_reset_password_url(raw_token)
    subject = "Reset your Stacker Stash password"
    text = (
        "We received a request to reset your Stacker Stash password.\n\n"
        f"Reset it here (expires in 20 minutes):\n{link}\n\n"
        "If you did not request a reset, you can ignore this email."
    )
    html = (
        "<p>We received a request to reset your Stacker Stash password.</p>"
        f'<p><a href="{link}">Reset your password</a> (expires in 20 minutes).</p>'
        "<p>If you did not request a reset, you can ignore this email.</p>"
    )
    return send_email(to=to, subject=subject, html=html, text=text)


def send_workspace_invite_email(
    *,
    to: str,
    raw_token: str,
    workspace_name: str,
    invited_by_email: str,
    role: str,
) -> bool:
    link = build_invite_url(raw_token)
    subject = f"You're invited to {workspace_name} on Stacker Stash"
    text = (
        f"{invited_by_email} invited you to the vault \"{workspace_name}\" "
        f"as {role} on Stacker Stash.\n\n"
        f"Accept the invite:\n{link}\n"
    )
    html = (
        f"<p><strong>{invited_by_email}</strong> invited you to the vault "
        f"<strong>{workspace_name}</strong> as <strong>{role}</strong>.</p>"
        f'<p><a href="{link}">Accept invitation</a></p>'
    )
    return send_email(to=to, subject=subject, html=html, text=text)
