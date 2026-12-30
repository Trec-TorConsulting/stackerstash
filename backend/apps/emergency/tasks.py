"""Dead man's switch midpoint reminders and auto-grant on expiry."""

from __future__ import annotations

import logging
from datetime import timedelta

from celery import shared_task
from django.utils import timezone

from apps.accounts.email import (
    send_email,
    send_emergency_access_midpoint_email,
    send_emergency_access_requested_email,
)
from apps.accounts.models import WorkspaceMembership

from .models import EmergencyAccessRequest

logger = logging.getLogger(__name__)


def _stamp_owner_notified(request: EmergencyAccessRequest) -> None:
    request.owner_notified_at = timezone.now()
    request.save(update_fields=["owner_notified_at"])


def notify_owner_access_requested(request: EmergencyAccessRequest) -> None:
    owner = request.workspace.owner
    try:
        if owner.email:
            send_emergency_access_requested_email(
                to=owner.email,
                workspace_name=request.workspace.name,
                beneficiary_name=request.beneficiary.name,
                beneficiary_email=request.beneficiary.email,
                expires_at=request.expires_at,
                waiting_period_days=request.beneficiary.waiting_period_days,
                _sender=send_email,
            )
    except Exception:
        logger.exception("Failed to email owner for emergency request %s", request.id)
    _stamp_owner_notified(request)


def notify_owner_midpoint_reminder(request: EmergencyAccessRequest) -> None:
    owner = request.workspace.owner
    try:
        if owner.email:
            send_emergency_access_midpoint_email(
                to=owner.email,
                workspace_name=request.workspace.name,
                beneficiary_name=request.beneficiary.name,
                beneficiary_email=request.beneficiary.email,
                expires_at=request.expires_at,
                _sender=send_email,
            )
    except Exception:
        logger.exception("Failed to email owner midpoint reminder for emergency request %s", request.id)
    _stamp_owner_notified(request)


def process_emergency_access_requests(*, now=None) -> dict[str, int]:
    now = now or timezone.now()
    pending = EmergencyAccessRequest.objects.filter(
        status__in=[
            EmergencyAccessRequest.Status.PENDING,
            EmergencyAccessRequest.Status.MIDPOINT_REMINDED,
        ]
    ).select_related("beneficiary", "workspace", "workspace__owner")

    midpoints = 0
    grants = 0
    for req in pending:
        wait = timedelta(days=req.beneficiary.waiting_period_days)
        midpoint = req.requested_at + (wait / 2)
        if (
            req.status == EmergencyAccessRequest.Status.PENDING
            and now >= midpoint
            and req.midpoint_notified_at is None
        ):
            notify_owner_midpoint_reminder(req)
            req.status = EmergencyAccessRequest.Status.MIDPOINT_REMINDED
            req.midpoint_notified_at = now
            req.save(update_fields=["status", "midpoint_notified_at"])
            midpoints += 1

        if now >= req.expires_at and req.status in {
            EmergencyAccessRequest.Status.PENDING,
            EmergencyAccessRequest.Status.MIDPOINT_REMINDED,
        }:
            # Auto-grant VIEWER membership for beneficiary email if a user exists.
            from django.contrib.auth import get_user_model

            User = get_user_model()
            user = User.objects.filter(email__iexact=req.beneficiary.email).first()
            if user:
                WorkspaceMembership.objects.update_or_create(
                    workspace=req.workspace,
                    user=user,
                    defaults={"role": WorkspaceMembership.Role.VIEWER},
                )
            req.status = EmergencyAccessRequest.Status.GRANTED
            req.resolved_at = now
            req.save(update_fields=["status", "resolved_at"])
            grants += 1
            logger.info("Auto-granted VIEWER for emergency request %s", req.id)

    return {"midpoints": midpoints, "grants": grants}


@shared_task(name="apps.emergency.tasks.process_emergency_access_requests_task")
def process_emergency_access_requests_task():
    return process_emergency_access_requests()
