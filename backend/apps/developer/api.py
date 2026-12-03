"""Developer API keys, webhooks, public Bearer items API, accounting & CDN integrations."""

from __future__ import annotations

import secrets
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Query, Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor, require_owner
from apps.accounts.models import PlanTier, require_tier
from apps.catalog.models import CollectionItem

from .accounting import run_accounting_sync
from .apikey_auth import ApiKeyAuth, require_api_scope
from .cdn import sync_wholesale_benchmarks
from .models import (
    ALL_SCOPES,
    READ_SCOPES,
    WEBHOOK_EVENTS,
    WRITE_SCOPES,
    AccountingConnection,
    AccountingSyncJob,
    ApiKey,
    CdnExchangeCredential,
    WebhookDeliveryLog,
    WebhookEndpoint,
    generate_api_key_material,
)
from .webhooks import validate_webhook_url

developer_router = Router(tags=["Developer"], auth=WorkspaceAuth())
integrations_router = Router(tags=["Integrations"], auth=WorkspaceAuth())
public_items_router = Router(tags=["Public API"], auth=ApiKeyAuth())


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class ApiKeyOut(Schema):
    id: UUID
    name: str
    key_prefix: str
    scopes: list[str]
    rate_limit_rpm: int
    last_used_at: datetime | None
    revoked_at: datetime | None
    created_at: datetime


class ApiKeyCreatedOut(ApiKeyOut):
    secret: str  # shown once


class ApiKeyIn(Schema):
    name: str
    scopes: list[str]
    rate_limit_rpm: int = 60


class WebhookOut(Schema):
    id: UUID
    url: str
    events: list[str]
    is_active: bool
    created_at: datetime


class WebhookCreatedOut(WebhookOut):
    secret: str


class WebhookIn(Schema):
    url: str
    events: list[str]
    is_active: bool = True


class DeliveryOut(Schema):
    id: UUID
    endpoint_id: UUID
    event: str
    delivery_id: str
    status: str
    status_code: int | None
    attempt_count: int
    next_retry_at: datetime | None
    last_error: str
    created_at: datetime


class PublicItemOut(Schema):
    id: UUID
    title: str
    category: str
    status: str
    quantity: int
    market_value_unit: Decimal | None
    year: str
    grade: str
    cert_number: str


class PublicItemIn(Schema):
    title: str
    category: str = CollectionItem.Category.COIN
    quantity: int = 1
    market_value_unit: Decimal | None = None
    notes: str = ""


class PublicItemListOut(Schema):
    count: int
    results: list[PublicItemOut]


class AccountingConnOut(Schema):
    id: UUID
    provider: str
    status: str
    realm_id: str
    account_mapping: dict[str, str]
    last_synced_at: datetime | None
    last_error: str


class AccountingConnectIn(Schema):
    provider: str
    realm_id: str = ""
    access_token: str
    refresh_token: str = ""
    account_mapping: dict[str, str] | None = None


class AccountingSyncIn(Schema):
    sales: list[dict[str, Any]]


class AccountingJobOut(Schema):
    id: UUID
    status: str
    entries_synced: int
    result: dict[str, Any]
    error: str
    created_at: datetime


class CdnCredOut(Schema):
    id: UUID
    has_credentials: bool
    last_sync_at: datetime | None
    last_error: str


class CdnCredIn(Schema):
    api_key: str = ""
    username: str = ""
    password: str = ""


class CdnSyncIn(Schema):
    quotes: list[dict[str, Any]] | None = None


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _gate_unlimited(request) -> None:
    require_editor(request)
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Developer API")


def _gate_dealer(request) -> None:
    require_editor(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Integrations")


def _validate_scopes(scopes: list[str], *, allow_write: bool) -> list[str]:
    cleaned = sorted({str(s).strip() for s in scopes if str(s).strip()})
    if not cleaned:
        raise HttpError(400, "At least one scope is required.")
    unknown = [s for s in cleaned if s not in ALL_SCOPES]
    if unknown:
        raise HttpError(400, f"Unknown scopes: {', '.join(unknown)}")
    if any(s in WRITE_SCOPES for s in cleaned) and not allow_write:
        raise HttpError(402, "Write scopes require Dealer Pro.")
    return cleaned


def _key_out(key: ApiKey, secret: str | None = None):
    data = dict(
        id=key.id,
        name=key.name,
        key_prefix=key.key_prefix,
        scopes=list(key.scopes or []),
        rate_limit_rpm=key.rate_limit_rpm,
        last_used_at=key.last_used_at,
        revoked_at=key.revoked_at,
        created_at=key.created_at,
    )
    if secret is None:
        return ApiKeyOut(**data)
    return ApiKeyCreatedOut(**data, secret=secret)


def _item_out(item: CollectionItem) -> PublicItemOut:
    return PublicItemOut(
        id=item.id,
        title=item.title,
        category=item.category,
        status=item.status,
        quantity=item.quantity,
        market_value_unit=item.market_value_unit,
        year=item.year or "",
        grade=item.grade or "",
        cert_number=item.cert_number or "",
    )


# ---------------------------------------------------------------------------
# API keys
# ---------------------------------------------------------------------------


@developer_router.get("/api-keys", response=list[ApiKeyOut])
def list_api_keys(request):
    _gate_unlimited(request)
    return [
        _key_out(k)
        for k in ApiKey.objects.filter(workspace=request.workspace, revoked_at__isnull=True)
    ]


@developer_router.post("/api-keys", response={201: ApiKeyCreatedOut})
def create_api_key(request, payload: ApiKeyIn):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Developer API")
    from apps.accounts.models import get_user_entitlement_status, tier_includes

    ent = get_user_entitlement_status(request.workspace.owner)
    allow_write = (not ent["enforce_tiers"]) or tier_includes(ent["tier"], PlanTier.DEALER_PRO)
    scopes = _validate_scopes(payload.scopes, allow_write=allow_write)
    if payload.rate_limit_rpm < 1 or payload.rate_limit_rpm > 6000:
        raise HttpError(400, "rate_limit_rpm must be between 1 and 6000.")
    full, prefix, digest = generate_api_key_material()
    key = ApiKey.objects.create(
        workspace=request.workspace,
        name=(payload.name or "").strip()[:80] or "API key",
        key_prefix=prefix,
        key_hash=digest,
        scopes=scopes,
        rate_limit_rpm=payload.rate_limit_rpm,
        created_by=request.user,
    )
    return 201, _key_out(key, secret=full)


@developer_router.delete("/api-keys/{key_id}", response={204: None})
def revoke_api_key(request, key_id: UUID):
    require_owner(request)
    key = get_object_or_404(ApiKey, id=key_id, workspace=request.workspace)
    key.revoked_at = timezone.now()
    key.save(update_fields=["revoked_at"])
    return 204, None


# ---------------------------------------------------------------------------
# Webhooks
# ---------------------------------------------------------------------------


@developer_router.get("/webhooks", response=list[WebhookOut])
def list_webhooks(request):
    _gate_dealer(request)
    return [
        WebhookOut(
            id=w.id, url=w.url, events=list(w.events or []), is_active=w.is_active, created_at=w.created_at
        )
        for w in WebhookEndpoint.objects.filter(workspace=request.workspace)
    ]


@developer_router.post("/webhooks", response={201: WebhookCreatedOut})
def create_webhook(request, payload: WebhookIn):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Webhooks")
    try:
        url = validate_webhook_url(payload.url)
    except Exception as exc:  # noqa: BLE001
        raise HttpError(400, str(exc)) from exc
    events = sorted({e for e in payload.events if e in WEBHOOK_EVENTS})
    if not events:
        raise HttpError(400, "Select at least one supported event.")
    secret = secrets.token_urlsafe(32)
    ep = WebhookEndpoint(workspace=request.workspace, url=url, events=events, is_active=payload.is_active, created_by=request.user)
    ep.set_secret(secret)
    ep.save()
    return 201, WebhookCreatedOut(
        id=ep.id, url=ep.url, events=events, is_active=ep.is_active, created_at=ep.created_at, secret=secret
    )


@developer_router.delete("/webhooks/{webhook_id}", response={204: None})
def delete_webhook(request, webhook_id: UUID):
    require_owner(request)
    ep = get_object_or_404(WebhookEndpoint, id=webhook_id, workspace=request.workspace)
    ep.delete()
    return 204, None


@developer_router.get("/webhooks/{webhook_id}/deliveries", response=list[DeliveryOut])
def list_deliveries(request, webhook_id: UUID, limit: int = 50):
    _gate_dealer(request)
    ep = get_object_or_404(WebhookEndpoint, id=webhook_id, workspace=request.workspace)
    limit = max(1, min(limit, 100))
    return [
        DeliveryOut(
            id=d.id,
            endpoint_id=ep.id,
            event=d.event,
            delivery_id=d.delivery_id,
            status=d.status,
            status_code=d.status_code,
            attempt_count=d.attempt_count,
            next_retry_at=d.next_retry_at,
            last_error=d.last_error,
            created_at=d.created_at,
        )
        for d in WebhookDeliveryLog.objects.filter(endpoint=ep)[:limit]
    ]


# ---------------------------------------------------------------------------
# Public Bearer items API  (/api/v1/public/items/)
# ---------------------------------------------------------------------------


class ItemQuery(Schema):
    limit: int = 50
    offset: int = 0


@public_items_router.get("/items", response=PublicItemListOut)
def public_list_items(request, params: Query[ItemQuery]):
    require_api_scope(request, "items:read")
    require_tier(request.workspace.owner, PlanTier.UNLIMITED, feature="Public API")
    limit = max(1, min(params.limit, 200))
    offset = max(0, params.offset)
    qs = CollectionItem.objects.filter(workspace=request.workspace).order_by("-created_at")
    total = qs.count()
    return PublicItemListOut(
        count=total, results=[_item_out(i) for i in qs[offset : offset + limit]]
    )


@public_items_router.post("/items", response={201: PublicItemOut})
def public_create_item(request, payload: PublicItemIn):
    require_api_scope(request, "items:write")
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Public API writes")
    title = (payload.title or "").strip()
    if not title:
        raise HttpError(400, "title is required.")
    item = CollectionItem.objects.create(
        workspace=request.workspace,
        title=title[:200],
        category=payload.category or CollectionItem.Category.COIN,
        quantity=max(1, int(payload.quantity or 1)),
        market_value_unit=payload.market_value_unit,
        notes=(payload.notes or "")[:2000],
    )
    return 201, _item_out(item)


# ---------------------------------------------------------------------------
# Accounting
# ---------------------------------------------------------------------------


@integrations_router.get("/accounting", response=list[AccountingConnOut])
def list_accounting(request):
    _gate_dealer(request)
    return [
        AccountingConnOut(
            id=c.id,
            provider=c.provider,
            status=c.status,
            realm_id=c.realm_id,
            account_mapping=c.account_mapping or {},
            last_synced_at=c.last_synced_at,
            last_error=c.last_error,
        )
        for c in AccountingConnection.objects.filter(workspace=request.workspace)
    ]


@integrations_router.post("/accounting/connect", response={201: AccountingConnOut})
def connect_accounting(request, payload: AccountingConnectIn):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="Accounting sync")
    provider = (payload.provider or "").upper()
    if provider not in AccountingConnection.Provider.values:
        raise HttpError(400, "provider must be QBO or XERO.")
    conn, _ = AccountingConnection.objects.get_or_create(
        workspace=request.workspace, provider=provider
    )
    conn.set_tokens({"access_token": payload.access_token, "refresh_token": payload.refresh_token})
    conn.realm_id = (payload.realm_id or "")[:64]
    if payload.account_mapping:
        conn.account_mapping = {str(k): str(v) for k, v in payload.account_mapping.items()}
    conn.status = AccountingConnection.Status.ACTIVE
    conn.last_error = ""
    conn.connected_by = request.user
    conn.save()
    return 201, AccountingConnOut(
        id=conn.id,
        provider=conn.provider,
        status=conn.status,
        realm_id=conn.realm_id,
        account_mapping=conn.account_mapping or {},
        last_synced_at=conn.last_synced_at,
        last_error=conn.last_error,
    )


@integrations_router.post("/accounting/{connection_id}/sync", response=AccountingJobOut)
def sync_accounting(request, connection_id: UUID, payload: AccountingSyncIn):
    _gate_dealer(request)
    conn = get_object_or_404(AccountingConnection, id=connection_id, workspace=request.workspace)
    if not payload.sales:
        raise HttpError(400, "sales list is required.")
    job = run_accounting_sync(conn, payload.sales)
    if job.status == AccountingSyncJob.Status.FAILED:
        raise HttpError(400, job.error or "Accounting sync failed.")
    return AccountingJobOut(
        id=job.id,
        status=job.status,
        entries_synced=job.entries_synced,
        result=job.result or {},
        error=job.error,
        created_at=job.created_at,
    )


# ---------------------------------------------------------------------------
# CDN / Greysheet
# ---------------------------------------------------------------------------


@integrations_router.get("/cdn-exchange", response=CdnCredOut | None)
def get_cdn(request):
    _gate_dealer(request)
    cred = CdnExchangeCredential.objects.filter(workspace=request.workspace).first()
    if cred is None:
        return None
    return CdnCredOut(
        id=cred.id,
        has_credentials=bool(cred.encrypted_credentials),
        last_sync_at=cred.last_sync_at,
        last_error=cred.last_error,
    )


@integrations_router.post("/cdn-exchange", response={201: CdnCredOut})
def upsert_cdn(request, payload: CdnCredIn):
    require_owner(request)
    require_tier(request.workspace.owner, PlanTier.DEALER_PRO, feature="CDN Exchange")
    cred, _ = CdnExchangeCredential.objects.get_or_create(workspace=request.workspace)
    cred.set_credentials(
        {"api_key": payload.api_key, "username": payload.username, "password": payload.password}
    )
    cred.created_by = request.user
    cred.last_error = ""
    cred.save()
    return 201, CdnCredOut(
        id=cred.id, has_credentials=True, last_sync_at=cred.last_sync_at, last_error=cred.last_error
    )


@integrations_router.post("/cdn-exchange/sync")
def sync_cdn(request, payload: CdnSyncIn):
    _gate_dealer(request)
    cred = CdnExchangeCredential.objects.filter(workspace=request.workspace).first()
    if cred is None:
        raise HttpError(404, "CDN credentials not configured.")
    try:
        return sync_wholesale_benchmarks(cred, quotes=payload.quotes)
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
