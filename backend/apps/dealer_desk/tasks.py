from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from celery import shared_task
from django.db import OperationalError
from django.db.models import Q
from django.utils import timezone

from apps.accounts.email import send_email
from apps.accounts.models import Workspace, has_dealer_suite

from .models import BuyTicket, CustomerProfile, DealerDeskSettings
from .privacy import delete_private_blob
from .services import dealer_alerts, effective_retention_days

logger = logging.getLogger(__name__)

_TASK_KW = dict(
    acks_late=True,
    reject_on_worker_lost=True,
    autoretry_for=(OperationalError,),
    retry_backoff=True,
    retry_jitter=True,
    max_retries=3,
)


@shared_task(name="apps.dealer_desk.tasks.send_dealer_alert_digests_task", **_TASK_KW)
def send_dealer_alert_digests_task() -> dict[str, Any]:
    """Daily digest of overdue memos and expiring/expired resale certificates to each dealer owner."""
    sent = 0
    checked = 0
    workspace_ids = set(
        Workspace.objects.filter(memo_outs__isnull=False).values_list("id", flat=True)
    ) | set(Workspace.objects.filter(resale_certificates__isnull=False).values_list("id", flat=True))
    for workspace in Workspace.objects.filter(id__in=workspace_ids).select_related("owner"):
        checked += 1
        if not has_dealer_suite(workspace.owner):
            continue
        alerts = dealer_alerts(workspace)
        if not alerts:
            continue
        lines = "\n".join(f"- {a['message']}" for a in alerts)
        html_lines = "".join(f"<li>{a['message']}</li>" for a in alerts)
        ok = send_email(
            to=workspace.owner.email,
            subject=f"Stacker Stash Dealer Desk: {len(alerts)} item(s) need attention",
            html=f"<p>Dealer Desk alerts for {workspace.name}:</p><ul>{html_lines}</ul>",
            text=f"Dealer Desk alerts for {workspace.name}:\n{lines}",
        )
        sent += 1 if ok else 0
    result = {"checked": checked, "sent": sent}
    logger.info("send_dealer_alert_digests_task: %s", result)
    return result


@shared_task(name="apps.dealer_desk.tasks.purge_expired_seller_ids_task", **_TASK_KW)
def purge_expired_seller_ids_task() -> dict[str, int]:
    """Delete seller ID photos/signatures once the police hold plus statutory retention has elapsed."""
    now = timezone.now()
    purged = 0
    tickets = BuyTicket.objects.filter(id_purged_at__isnull=True).filter(
        ~Q(id_photo_path="") | ~Q(signature_path="")
    ).select_related("workspace")
    for ticket in tickets:
        settings_row = DealerDeskSettings.objects.filter(workspace_id=ticket.workspace_id).first()
        retention = (
            effective_retention_days(settings_row)
            if settings_row is not None
            else effective_retention_days(DealerDeskSettings())
        )
        anchor = ticket.hold_until or ticket.created_at
        if anchor + timedelta(days=retention) > now:
            continue
        CustomerProfile.objects.filter(
            workspace_id=ticket.workspace_id, id_photo_path=ticket.id_photo_path
        ).exclude(id_photo_path="").update(id_photo_path="", id_metadata={}, dl_number_last4="")
        delete_private_blob(ticket.id_photo_path)
        delete_private_blob(ticket.signature_path)
        ticket.id_photo_path = ""
        ticket.signature_path = ""
        ticket.id_metadata = {}
        ticket.id_purged_at = now
        ticket.save(update_fields=["id_photo_path", "signature_path", "id_metadata", "id_purged_at"])
        purged += 1
    logger.info("purge_expired_seller_ids_task purged=%s", purged)
    return {"purged": purged}
