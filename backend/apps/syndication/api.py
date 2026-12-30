"""Omnichannel listing syndication API: previews, CSV/ZIP/Markdown exports, OAuth connections, API sync."""

from __future__ import annotations

import hashlib
import re
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor, require_owner
from apps.accounts.models import record_audit_event

from . import channels as ch
from .adapters import DEFAULT_PAYMENT_PRESETS, DEFAULT_SHIPPING_PRESET, PAYMENT_PRESETS, SHIPPING_PRESETS
from .clients import ChannelApiError, ChannelNotConfigured, OAuthStateError, complete_oauth, start_oauth
from .models import ChannelConnection, ChannelListingLink, ListingExportJob
from .service import ChannelExportService, ConnectionRequired, SyndicationError

syndication_router = Router(tags=["Syndication"], auth=WorkspaceAuth())

MAX_JOBS = 50
_CONFIG_KEYS = {
    ChannelConnection.Channel.EBAY: {
        "fulfillment_policy_id", "payment_policy_id", "return_policy_id", "merchant_location_key", "category_id",
    },
    ChannelConnection.Channel.SHOPIFY: {"location_id"},
}
_CONFIG_VALUE_RE = re.compile(r"^[A-Za-z0-9_.:-]{1,64}$")


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _gate(request, channel: str) -> ch.ChannelSpec:
    """Editor/Owner in the vault AND the vault owner's plan includes `channel` (HTTP 402 otherwise)."""
    require_editor(request)
    try:
        return ch.assert_channel_access(request.workspace.owner, channel)
    except ch.UnknownChannel as exc:
        raise HttpError(400, str(exc)) from exc


def _service(request) -> ChannelExportService:
    return ChannelExportService(request.workspace, request.user, request)


def _wrap(fn, *args, **kwargs):
    """Translate service/adapter errors into HTTP errors."""
    try:
        return fn(*args, **kwargs)
    except ConnectionRequired as exc:
        raise HttpError(409, str(exc)) from exc
    except ChannelNotConfigured as exc:
        raise HttpError(503, str(exc)) from exc
    except ChannelApiError as exc:
        raise HttpError(502, str(exc)) from exc
    except OAuthStateError as exc:
        raise HttpError(400, str(exc)) from exc
    except (SyndicationError, ValueError, ArithmeticError, TypeError) as exc:
        raise HttpError(400, str(exc) or "Invalid request.") from exc


def _overrides(raw: dict[str, Decimal] | None) -> dict[str, Decimal]:
    return {str(k): v for k, v in (raw or {}).items()}


def _audit(request, action: str, job: ListingExportJob | None = None, **diff: Any) -> None:
    record_audit_event(
        action=action,
        actor=request.user,
        target_model="ListingExportJob" if job else "ChannelConnection",
        target_id=str(job.id) if job else "",
        workspace_id=request.workspace.id,
        diff=diff or None,
        request=request,
    )


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class ChannelOut(Schema):
    code: str
    label: str
    kind: str
    min_tier: str
    required_plan: str
    accessible: bool
    fee_pct: Decimal
    fee_fixed: Decimal
    fee_note: str
    connected: bool | None = None
    needs_reauth: bool = False


class ChannelsOut(Schema):
    channels: list[ChannelOut]
    shipping_presets: dict[str, str]
    payment_presets: dict[str, str]
    default_shipping_preset: str
    default_payment_presets: list[str]


class PreviewIn(Schema):
    channel: str
    item_ids: list[UUID]
    price_overrides: dict[str, Decimal] | None = None
    fee_pct_override: Decimal | None = None


class PreviewLineOut(Schema):
    item_id: UUID
    title: str
    quantity: int
    unit_price: Decimal
    cost_basis: Decimal | None
    photo_count: int
    gross: Decimal
    fee: Decimal
    net_proceeds: Decimal
    net_profit: Decimal | None


class PreviewTotalsOut(Schema):
    gross: Decimal
    fee: Decimal
    net_proceeds: Decimal
    net_profit: Decimal | None


class PreviewOut(Schema):
    channel: str
    fee_pct: Decimal
    fee_fixed: Decimal
    fee_note: str
    items: list[PreviewLineOut]
    totals: PreviewTotalsOut


class ExportIn(Schema):
    channel: str
    item_ids: list[UUID]
    options: dict[str, Any] | None = None
    price_overrides: dict[str, Decimal] | None = None
    hold_override_reason: str | None = None


class PmsforsaleIn(Schema):
    item_ids: list[UUID]
    username: str
    shipping_preset: str = DEFAULT_SHIPPING_PRESET
    payment_presets: list[str] | None = None
    notes: str = ""
    price_overrides: dict[str, Decimal] | None = None
    proof_photo_id: UUID | None = None
    include_proof: bool = True
    hold_override_reason: str | None = None


class JobOut(Schema):
    id: UUID
    channel: str
    status: str
    row_count: int
    artifact_url: str
    proof_image_url: str = ""
    result: dict[str, Any]
    error: str
    created_at: datetime


class SyncIn(Schema):
    channel: str
    item_ids: list[UUID]
    connection_id: UUID | None = None
    pricing_mode: str = ChannelListingLink.PricingMode.FIXED
    premium_amount: Decimal = Decimal("0")
    min_price_delta_pct: Decimal = Decimal("0.5")
    price_overrides: dict[str, Decimal] | None = None
    publish: bool = True
    hold_override_reason: str | None = None


class SyncResultOut(Schema):
    item_id: UUID
    status: str
    error: str = ""
    external_id: str = ""
    message: str = ""
    price: Decimal | None = None


class SyncOut(Schema):
    job_id: UUID
    status: str
    results: list[SyncResultOut]


class ConnectionOut(Schema):
    id: UUID
    channel: str
    shop_domain: str
    status: str
    config: dict[str, Any]
    last_error: str
    access_expires_at: datetime | None
    created_at: datetime


class OAuthIn(Schema):
    code: str | None = None
    state: str | None = None
    shop_domain: str = ""


class OAuthOut(Schema):
    authorize_url: str | None = None
    state: str | None = None
    connection: ConnectionOut | None = None


class ConnectionConfigIn(Schema):
    config: dict[str, str]


class LinkOut(Schema):
    id: UUID
    item_id: UUID
    item_title: str
    connection_id: UUID
    channel: str
    external_id: str
    asking_price: Decimal | None
    last_synced_price: Decimal | None
    pricing_mode: str
    premium_amount: Decimal
    min_price_delta_pct: Decimal
    status: str
    last_error: str
    last_synced_at: datetime | None


class LinkPatchIn(Schema):
    pricing_mode: str | None = None
    premium_amount: Decimal | None = None
    min_price_delta_pct: Decimal | None = None
    status: str | None = None


class LinkQuery(Schema):
    item_id: UUID | None = None


def _job_out(job: ListingExportJob) -> JobOut:
    from config.media_signing import build_signed_media_url

    result = dict(job.result or {})
    proof_path = result.pop("proof_image_path", "")
    return JobOut(
        id=job.id,
        channel=job.channel,
        status=job.status,
        row_count=job.row_count,
        artifact_url=job.artifact_url,
        proof_image_url=build_signed_media_url(proof_path, ttl_seconds=7 * 24 * 3600) if proof_path else "",
        result=result,
        error=job.error,
        created_at=job.created_at,
    )


def _conn_out(conn: ChannelConnection) -> ConnectionOut:
    return ConnectionOut(
        id=conn.id,
        channel=conn.channel,
        shop_domain=conn.shop_domain,
        status=conn.status,
        config=conn.config or {},
        last_error=conn.last_error,
        access_expires_at=conn.access_expires_at,
        created_at=conn.created_at,
    )


def _link_out(link: ChannelListingLink) -> LinkOut:
    return LinkOut(
        id=link.id,
        item_id=link.item_id,
        item_title=link.item.title,
        connection_id=link.connection_id,
        channel=link.channel,
        external_id=link.external_id,
        asking_price=link.asking_price,
        last_synced_price=link.last_synced_price,
        pricing_mode=link.pricing_mode,
        premium_amount=link.premium_amount,
        min_price_delta_pct=link.min_price_delta_pct,
        status=link.status,
        last_error=link.last_error,
        last_synced_at=link.last_synced_at,
    )


# ---------------------------------------------------------------------------
# Catalog / preview
# ---------------------------------------------------------------------------


@syndication_router.get("/channels", response=ChannelsOut)
def list_channels(request):
    """Channel catalog with tier availability for the vault owner's plan (read-only, any vault member)."""
    owner = request.workspace.owner
    connections = {
        c.channel: c for c in ChannelConnection.objects.filter(workspace=request.workspace)
        .exclude(status=ChannelConnection.Status.REVOKED)
    }
    out = []
    for spec in ch.CHANNELS.values():
        conn = connections.get(spec.connection_channel) if spec.connection_channel else None
        out.append(ChannelOut(
            code=spec.code, label=spec.label, kind=spec.kind, min_tier=str(spec.min_tier),
            required_plan=ch.required_tier_label(spec), accessible=ch.channel_accessible(owner, spec),
            fee_pct=spec.fee_pct, fee_fixed=spec.fee_fixed, fee_note=spec.fee_note,
            connected=(conn is not None) if spec.kind == "API" else None,
            needs_reauth=bool(conn and conn.status == ChannelConnection.Status.NEEDS_REAUTH),
        ))
    return ChannelsOut(
        channels=out,
        shipping_presets={k: v["label"] for k, v in SHIPPING_PRESETS.items()},
        payment_presets={k: v["label"] for k, v in PAYMENT_PRESETS.items()},
        default_shipping_preset=DEFAULT_SHIPPING_PRESET,
        default_payment_presets=list(DEFAULT_PAYMENT_PRESETS),
    )


@syndication_router.post("/preview", response=PreviewOut)
def preview(request, payload: PreviewIn):
    """Per-item channel fee and net-profit estimate (tier-gated per channel)."""
    _gate(request, payload.channel)
    return _wrap(
        _service(request).preview,
        payload.channel, payload.item_ids,
        price_overrides=_overrides(payload.price_overrides), fee_pct_override=payload.fee_pct_override,
    )


# ---------------------------------------------------------------------------
# File exports
# ---------------------------------------------------------------------------


@syndication_router.post("/export", response=JobOut)
def export(request, payload: ExportIn):
    """Generate a Whatnot / eBay CSV, HiBid ZIP or Markdown export and record a `ListingExportJob`."""
    spec = _gate(request, payload.channel)
    if spec.code == ch.REDDIT_PMSFORSALE:
        raise HttpError(400, "Use /syndication/pmsforsale for r/pmsforsale posts.")
    job, artifact = _wrap(
        _service(request).export,
        spec.code, payload.item_ids,
        options=payload.options, price_overrides=_overrides(payload.price_overrides),
        hold_override_reason=payload.hold_override_reason,
    )
    _audit(request, "syndication.export", job, channel=spec.code, items=len(payload.item_ids))
    return _job_out(job)


@syndication_router.post("/pmsforsale", response=JobOut)
def pmsforsale(request, payload: PmsforsaleIn):
    """`r/pmsforsale` Markdown post + `u/<username>` / date watermarked proof photo."""
    _gate(request, ch.REDDIT_PMSFORSALE)
    options = {
        "username": payload.username,
        "shipping_preset": payload.shipping_preset,
        "payment_presets": payload.payment_presets or list(DEFAULT_PAYMENT_PRESETS),
        "notes": payload.notes,
    }
    job, _proof = _wrap(
        _service(request).pmsforsale,
        payload.item_ids,
        options=options, price_overrides=_overrides(payload.price_overrides),
        proof_photo_id=payload.proof_photo_id, include_proof=payload.include_proof,
        hold_override_reason=payload.hold_override_reason,
    )
    _audit(request, "syndication.pmsforsale", job, items=len(payload.item_ids))
    return _job_out(job)


@syndication_router.get("/jobs", response=list[JobOut])
def list_jobs(request, limit: int = 20):
    require_editor(request)
    limit = max(1, min(limit, MAX_JOBS))
    return [_job_out(j) for j in ListingExportJob.objects.filter(workspace=request.workspace)[:limit]]


@syndication_router.get("/jobs/{job_id}", response=JobOut)
def get_job(request, job_id: UUID):
    require_editor(request)
    return _job_out(get_object_or_404(ListingExportJob, id=job_id, workspace=request.workspace))


# ---------------------------------------------------------------------------
# Connections (OAuth)
# ---------------------------------------------------------------------------

_CONNECTION_CHANNEL_GATES = {
    ChannelConnection.Channel.EBAY: ch.EBAY_API,
    ChannelConnection.Channel.SHOPIFY: ch.SHOPIFY,
}


def _connection_channel(raw: str) -> str:
    code = (raw or "").upper()
    if code not in _CONNECTION_CHANNEL_GATES:
        raise HttpError(404, "Unknown connection channel.")
    return code


@syndication_router.get("/connections", response=list[ConnectionOut])
def list_connections(request):
    require_editor(request)
    return [_conn_out(c) for c in ChannelConnection.objects.filter(workspace=request.workspace)]


@syndication_router.post("/connections/{channel}/oauth", response=OAuthOut)
def connection_oauth(request, channel: str, payload: OAuthIn):
    """Two-step OAuth: without `code` returns the consent URL; with `code`+`state` stores encrypted tokens."""
    code = _connection_channel(channel)
    require_owner(request)
    ch.assert_channel_access(request.workspace.owner, _CONNECTION_CHANNEL_GATES[code])
    if not payload.code:
        started = _wrap(start_oauth, request.workspace, request.user, code, payload.shop_domain)
        return OAuthOut(authorize_url=started["authorize_url"], state=started["state"])
    if not payload.state:
        raise HttpError(400, "OAuth state is required.")
    conn = _wrap(
        complete_oauth, request.workspace, request.user, code,
        code=payload.code, state=payload.state, shop_domain=payload.shop_domain,
    )
    record_audit_event(
        action="syndication.connection.connected", actor=request.user, target_model="ChannelConnection",
        target_id=str(conn.id), workspace_id=request.workspace.id, diff={"channel": code}, request=request,
    )
    return OAuthOut(connection=_conn_out(conn))


@syndication_router.patch("/connections/{connection_id}", response=ConnectionOut)
def update_connection_config(request, connection_id: UUID, payload: ConnectionConfigIn):
    """Store non-secret channel settings (eBay business policy IDs, merchant location key, Shopify location)."""
    require_owner(request)
    conn = get_object_or_404(ChannelConnection, id=connection_id, workspace=request.workspace)
    allowed = _CONFIG_KEYS.get(conn.channel, set())
    cfg = dict(conn.config or {})
    for key, value in payload.config.items():
        if key not in allowed:
            raise HttpError(400, f"Unsupported setting '{key}'.")
        value = (value or "").strip()
        if value and not _CONFIG_VALUE_RE.fullmatch(value):
            raise HttpError(400, f"Invalid value for '{key}'.")
        if value:
            cfg[key] = value
        else:
            cfg.pop(key, None)
    conn.config = cfg
    conn.save(update_fields=["config", "updated_at"])
    return _conn_out(conn)


@syndication_router.delete("/connections/{connection_id}", response={204: None})
def delete_connection(request, connection_id: UUID):
    """Disconnect: destroys stored tokens and removes listing links (remote listings are not touched)."""
    require_owner(request)
    conn = get_object_or_404(ChannelConnection, id=connection_id, workspace=request.workspace)
    record_audit_event(
        action="syndication.connection.disconnected", actor=request.user, target_model="ChannelConnection",
        target_id=str(conn.id), workspace_id=request.workspace.id, diff={"channel": conn.channel}, request=request,
    )
    conn.delete()
    return Status(204, None)


# ---------------------------------------------------------------------------
# API sync + listing links
# ---------------------------------------------------------------------------


@syndication_router.post("/sync", response=SyncOut)
def sync(request, payload: SyncIn):
    """Push items to eBay (Inventory + Offer) or Shopify (Product + Metafields) via the connected account."""
    spec = _gate(request, payload.channel)
    if spec.kind != "API":
        raise HttpError(400, f"{spec.label} is a file export; use /syndication/export.")
    job, results = _wrap(
        _service(request).sync,
        spec.code, payload.item_ids,
        options={
            "pricing_mode": payload.pricing_mode, "premium_amount": payload.premium_amount,
            "min_price_delta_pct": payload.min_price_delta_pct, "publish": payload.publish,
        },
        price_overrides=_overrides(payload.price_overrides),
        hold_override_reason=payload.hold_override_reason, connection_id=payload.connection_id,
    )
    _audit(request, "syndication.sync", job, channel=spec.code, items=len(payload.item_ids), status=job.status)
    return SyncOut(
        job_id=job.id, status=job.status, results=[SyncResultOut(**r) for r in results]
    )


@syndication_router.get("/links", response=list[LinkOut])
def list_links(request, params: Query[LinkQuery]):
    require_editor(request)
    qs = ChannelListingLink.objects.filter(workspace=request.workspace).select_related("item")
    if params.item_id:
        qs = qs.filter(item_id=params.item_id)
    return [_link_out(link) for link in qs[:500]]


@syndication_router.patch("/links/{link_id}", response=LinkOut)
def update_link(request, link_id: UUID, payload: LinkPatchIn):
    """Adjust spot-peg pricing mode, premium, minimum delta threshold or pause a link."""
    link = get_object_or_404(
        ChannelListingLink.objects.select_related("item"), id=link_id, workspace=request.workspace
    )
    _gate(request, ch.SHOPIFY if link.channel == ChannelConnection.Channel.SHOPIFY else ch.EBAY_API)
    if payload.pricing_mode is not None:
        if payload.pricing_mode not in ChannelListingLink.PricingMode.values:
            raise HttpError(400, "pricing_mode must be FIXED or SPOT_PLUS_PREMIUM.")
        if link.channel != ChannelConnection.Channel.SHOPIFY and payload.pricing_mode != "FIXED":
            raise HttpError(400, "Spot-pegged pricing is only available for Shopify.")
        link.pricing_mode = payload.pricing_mode
    if payload.premium_amount is not None:
        link.premium_amount = payload.premium_amount
    if payload.min_price_delta_pct is not None:
        if not Decimal("0") <= payload.min_price_delta_pct <= Decimal("100"):
            raise HttpError(400, "min_price_delta_pct must be between 0 and 100.")
        link.min_price_delta_pct = payload.min_price_delta_pct
    if payload.status is not None:
        if payload.status not in {ChannelListingLink.Status.ACTIVE, ChannelListingLink.Status.PAUSED}:
            raise HttpError(400, "status must be ACTIVE or PAUSED.")
        link.status = payload.status
    link.save()
    return _link_out(link)


def _ebay_deletion_endpoint_url(request) -> str:
    host = request.get_host()
    is_local = host.startswith(("localhost", "127.0.0.1", "testserver"))
    scheme = request.scheme if is_local else "https"
    if not is_local and (request.is_secure() or request.META.get("HTTP_X_FORWARDED_PROTO") == "https"):
        scheme = "https"
    path = request.path.rstrip("/") or request.path
    return f"{scheme}://{host}{path}"


@syndication_router.get("/ebay/account-deletion", auth=None)
def ebay_account_deletion_challenge(request, challenge_code: str = Query(...)):
    """eBay Marketplace Account Deletion GET challenge-response verification."""
    from apps.accounts.platform_settings import get_platform_setting

    token = (get_platform_setting("EBAY_MARKETPLACE_VERIFICATION_TOKEN") or "").strip()
    if not token:
        raise HttpError(503, "eBay Marketplace Account Deletion verification token is not configured.")
    endpoint_url = _ebay_deletion_endpoint_url(request)
    digest = hashlib.sha256(f"{challenge_code}{token}{endpoint_url}".encode()).hexdigest()
    return {"challengeResponse": digest}


@syndication_router.post("/ebay/account-deletion", auth=None)
def ebay_account_deletion_notify(request):
    """eBay Marketplace Account Deletion POST notification handler."""
    import json

    try:
        body = json.loads(request.body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        body = {}
    data = (body.get("notification") or {}).get("data") or {}
    identifiers = {
        str(val).strip().lower()
        for val in (data.get("userId"), data.get("username"))
        if str(val or "").strip()
    }
    removed = 0
    if identifiers:
        for conn in ChannelConnection.objects.filter(channel=ChannelConnection.Channel.EBAY):
            if conn.shop_domain.strip().lower() in identifiers:
                conn.delete()
                removed += 1
    return {"status": "acknowledged", "removed": removed}
