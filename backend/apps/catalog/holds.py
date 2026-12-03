"""Secondhand-dealer police hold lock: block sale / POS checkout / marketplace export until `hold_until`."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from django.utils import timezone
from ninja.errors import HttpError

from apps.accounts.auth import get_request_workspace_role
from apps.accounts.models import WorkspaceMembership, record_audit_event

from .models import CollectionItem

HOLD_PERIOD_ACTIVE = "HOLD_PERIOD_ACTIVE"
# Status transitions that count as a sale / listing and are therefore blocked while an item is held.
HOLD_BLOCKED_STATUSES = frozenset(
    {CollectionItem.Status.SOLD, CollectionItem.Status.FOR_SALE, CollectionItem.Status.FOR_TRADE}
)


class HoldPeriodActive(Exception):
    """Raised (HTTP 409 `HOLD_PERIOD_ACTIVE`) when an item under a police hold is sold or listed."""

    def __init__(self, *, hold_until: datetime, item_ids: list[str], titles: list[str]) -> None:
        self.hold_until = hold_until
        self.item_ids = item_ids
        self.titles = titles
        label = ", ".join(titles[:3]) + ("..." if len(titles) > 3 else "")
        self.detail = (
            f"Police hold active until {hold_until.isoformat()} for: {label}. "
            "A vault Owner may override with an audit reason."
        )
        super().__init__(self.detail)


def held_items(items: Iterable[CollectionItem], *, now: datetime | None = None) -> list[CollectionItem]:
    now = now or timezone.now()
    return [i for i in items if i.hold_until is not None and i.hold_until > now]


def assert_not_on_hold(
    items: Iterable[CollectionItem] | CollectionItem,
    *,
    request=None,
    override_reason: str | None = None,
    action: str = "sale",
) -> None:
    """Raise `HoldPeriodActive` unless no item is held or an OWNER supplies `override_reason`.

    An override is audit-logged per item. Non-owners supplying a reason receive HTTP 403.
    """
    if isinstance(items, CollectionItem):
        items = [items]
    blocked = held_items(items)
    if not blocked:
        return
    reason = (override_reason or "").strip()
    if reason and request is not None:
        role = get_request_workspace_role(request)
        if role != WorkspaceMembership.Role.OWNER:
            raise HttpError(403, "Only a vault Owner can override a police hold.")
        for item in blocked:
            record_audit_event(
                action="dealer.hold_override",
                actor=request.user,
                target_model="CollectionItem",
                target_id=str(item.id),
                workspace_id=item.workspace_id,
                diff={
                    "reason": reason[:500],
                    "hold_until": item.hold_until.isoformat() if item.hold_until else None,
                    "blocked_action": action,
                },
                request=request,
            )
        return
    latest = max(i.hold_until for i in blocked)  # type: ignore[type-var]
    raise HoldPeriodActive(
        hold_until=latest,
        item_ids=[str(i.id) for i in blocked],
        titles=[i.title for i in blocked],
    )
