"""Thermal label studio, offline coin-show POS, staff PIN audit and the public TV spot board (DEALER_PRO)."""

import re
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.http import HttpResponse
from django.shortcuts import get_object_or_404
from ninja import Query, Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, enforce_rate_limit, require_editor, require_owner
from apps.accounts.models import has_dealer_suite, record_audit_event, require_dealer_pro
from apps.catalog.models import CollectionItem

from . import services as svc
from . import staff as staff_svc
from .cipher import CipherError, normalize_cipher
from .labels import LABEL_SIZES, LabelError, render_pdf, render_zpl
from .models import (
    PosTransaction,
    StaffAuditLog,
    StaffPinProfile,
    StateBullionTaxRule,
    TvBoardConfig,
)
from .receipts import render_receipt_pdf
from .tax_seed import US_STATE_CODES

pos_router = Router(tags=["POS"], auth=WorkspaceAuth())

MAX_LABEL_ITEMS = 200
ACTION_RE = re.compile(r"^[a-z][a-z_]*(\.[a-z][a-z_]*)+$")


def _gate(request, feature: str) -> None:
    """OWNER/EDITOR in the vault AND the vault owner's plan includes DEALER_PRO (HTTP 402 otherwise)."""
    require_editor(request)
    require_dealer_pro(request.workspace.owner, feature=feature)


def _gate_owner(request, feature: str) -> None:
    require_owner(request)
    require_dealer_pro(request.workspace.owner, feature=feature)


# ---------------------------------------------------------------------------
# Settings (cost cipher, shop state / tax, surcharge)
# ---------------------------------------------------------------------------


class PosSettingsOut(Schema):
    cost_cipher: str
    default_state_code: str
    local_tax_rate: str
    card_surcharge_pct: str
    receipt_footer: str
    shop_name: str
    tax_rule_overrides: dict[str, Any]


class PosSettingsIn(Schema):
    cost_cipher: str | None = None
    default_state_code: str | None = None
    local_tax_rate: Decimal | None = None
    card_surcharge_pct: Decimal | None = None
    receipt_footer: str | None = None
    shop_name: str | None = None
    tax_rule_overrides: dict[str, Any] | None = None


def _settings_out(cfg) -> PosSettingsOut:
    return PosSettingsOut(
        cost_cipher=cfg.cost_cipher,
        default_state_code=cfg.default_state_code,
        local_tax_rate=str(cfg.local_tax_rate),
        card_surcharge_pct=str(cfg.card_surcharge_pct),
        receipt_footer=cfg.receipt_footer,
        shop_name=cfg.shop_name,
        tax_rule_overrides=cfg.tax_rule_overrides or {},
    )


@pos_router.get("/settings", response=PosSettingsOut)
def get_settings(request):
    _gate(request, "Point of Sale")
    return _settings_out(svc.get_pos_settings(request.workspace))


@pos_router.put("/settings", response=PosSettingsOut)
def update_settings(request, payload: PosSettingsIn):
    _gate_owner(request, "Point of Sale")
    cfg = svc.get_pos_settings(request.workspace)
    data = payload.dict(exclude_unset=True)
    if data.get("cost_cipher") is not None:
        try:
            cfg.cost_cipher = normalize_cipher(data["cost_cipher"])
        except CipherError as exc:
            raise HttpError(400, str(exc)) from exc
    if data.get("default_state_code") is not None:
        code = data["default_state_code"].strip().upper()
        if code and code not in US_STATE_CODES:
            raise HttpError(400, "Unknown US state code.")
        cfg.default_state_code = code
    if data.get("local_tax_rate") is not None:
        if not (Decimal("0") <= data["local_tax_rate"] <= Decimal("30")):
            raise HttpError(400, "local_tax_rate must be between 0 and 30 (percent).")
        cfg.local_tax_rate = data["local_tax_rate"]
    if data.get("card_surcharge_pct") is not None:
        if not (Decimal("0") <= data["card_surcharge_pct"] <= Decimal("10")):
            raise HttpError(400, "card_surcharge_pct must be between 0 and 10 (percent).")
        cfg.card_surcharge_pct = data["card_surcharge_pct"]
    for field in ("receipt_footer", "shop_name"):
        if data.get(field) is not None:
            setattr(cfg, field, data[field].strip()[:300])
    if data.get("tax_rule_overrides") is not None:
        cfg.tax_rule_overrides = _clean_overrides(data["tax_rule_overrides"])
    cfg.save()
    record_audit_event(
        action="pos.settings.updated",
        actor=request.user,
        target_model="DealerPosSettings",
        target_id=str(cfg.pk),
        workspace_id=request.workspace.id,
        # The cipher key is deliberately never written to logs.
        diff={k: (str(v) if isinstance(v, Decimal) else v) for k, v in data.items() if k != "cost_cipher"},
        request=request,
    )
    return _settings_out(cfg)


def _clean_overrides(raw: dict[str, Any]) -> dict[str, Any]:
    from .tax import RULE_FIELDS

    out: dict[str, Any] = {}
    for state, fields in raw.items():
        code = str(state).upper()
        if code not in US_STATE_CODES or not isinstance(fields, dict):
            raise HttpError(400, f"Invalid tax override for {state}.")
        clean = {}
        for key, val in fields.items():
            if key not in RULE_FIELDS:
                raise HttpError(400, f"Unknown tax rule field: {key}")
            if key == "min_threshold_usd":
                try:
                    if Decimal(str(val)) < 0:
                        raise ValueError
                except (ValueError, ArithmeticError) as exc:
                    raise HttpError(400, "min_threshold_usd must be >= 0.") from exc
                clean[key] = str(val)
            else:
                clean[key] = bool(val)
        if clean:
            out[code] = clean
    return out


# ---------------------------------------------------------------------------
# State tax rules & shared calculator
# ---------------------------------------------------------------------------


class TaxRuleOut(Schema):
    state_code: str
    state_name: str
    is_fully_exempt: bool
    min_threshold_usd: str
    applies_to_bullion: bool
    applies_to_numismatics: bool
    applies_to_currency: bool
    notes: str
    overridden: bool


class TaxRulePatch(Schema):
    is_fully_exempt: bool | None = None
    min_threshold_usd: Decimal | None = None
    applies_to_bullion: bool | None = None
    applies_to_numismatics: bool | None = None
    applies_to_currency: bool | None = None
    notes: str | None = None


@pos_router.get("/tax-rules", response=list[TaxRuleOut])
def list_tax_rules(request):
    """All state rules with this vault's overrides applied (cached by the PWA for offline checkout)."""
    _gate(request, "Point of Sale")
    cfg = svc.get_pos_settings(request.workspace)
    return [svc.rule_payload(r, cfg.tax_rule_overrides) for r in StateBullionTaxRule.objects.all()]


@pos_router.put("/tax-rules/{state_code}", response=TaxRuleOut)
def update_tax_rule(request, state_code: str, payload: TaxRulePatch):
    """Global-Admin-only edit of the seeded default for a state."""
    if not (request.user.is_staff or request.user.is_superuser):
        raise HttpError(403, "Global Admin access required.")
    rule = get_object_or_404(StateBullionTaxRule, state_code=state_code.upper())
    data = payload.dict(exclude_unset=True)
    if data.get("min_threshold_usd") is not None and data["min_threshold_usd"] < 0:
        raise HttpError(400, "min_threshold_usd must be >= 0.")
    for key, val in data.items():
        if val is not None:
            setattr(rule, key, val)
    rule.save()
    rule.refresh_from_db()
    record_audit_event(
        action="pos.tax_rule.updated",
        actor=request.user,
        target_model="StateBullionTaxRule",
        target_id=rule.state_code,
        workspace_id=request.workspace.id,
        diff={k: str(v) for k, v in data.items()},
        request=request,
    )
    return svc.rule_payload(rule)


class SaleLineIn(Schema):
    tax_class: str = "NUMISMATIC"
    amount: Decimal


class TaxCalcIn(Schema):
    lines: list[SaleLineIn]
    state_code: str | None = None
    trade_in_credit: Decimal = Decimal("0")
    card_amount: Decimal = Decimal("0")
    customer_id: UUID | None = None
    resale_exempt: bool = False


@pos_router.post("/tax/calculate", response=dict[str, Any])
def calculate_tax(request, payload: TaxCalcIn):
    _gate(request, "Point of Sale")
    if len(payload.lines) > 200:
        raise HttpError(400, "Too many lines.")
    return svc.calculate_sale(
        request.workspace,
        lines=[ln.dict() for ln in payload.lines],
        state_code=payload.state_code,
        trade_in_credit=payload.trade_in_credit,
        card_amount=payload.card_amount,
        customer_id=payload.customer_id,
        resale_exempt=payload.resale_exempt,
    )


# ---------------------------------------------------------------------------
# Catalog snapshot & lookup
# ---------------------------------------------------------------------------


@pos_router.get("/catalog", response=list[dict[str, Any]])
def pos_catalog(request):
    """Sellable inventory snapshot with SKUs, tax classes and holds for offline scan-to-cart."""
    _gate(request, "Point of Sale")
    return svc.catalog_snapshot(request.workspace)


@pos_router.get("/items/lookup", response=list[dict[str, Any]])
def lookup_items(request, code: str = Query(...)):
    _gate(request, "Point of Sale")
    return [svc.item_pos_payload(i) for i in svc.find_items_by_code(request.workspace, code)]


# ---------------------------------------------------------------------------
# Labels
# ---------------------------------------------------------------------------


class LabelItemIn(Schema):
    item_id: UUID
    asking_price: Decimal | None = None
    copies: int = 1


class LabelRenderIn(Schema):
    items: list[LabelItemIn]
    size: str = "FLIP"
    format: str = "ZPL"
    include_cost: bool = True


@pos_router.post("/labels/render")
def render_labels(request, payload: LabelRenderIn):
    _gate(request, "Thermal Label Studio")
    size = payload.size.upper()
    fmt = payload.format.upper()
    if size not in LABEL_SIZES:
        raise HttpError(400, f"size must be one of {', '.join(LABEL_SIZES)}.")
    if fmt not in {"ZPL", "PDF"}:
        raise HttpError(400, "format must be ZPL or PDF.")
    if not payload.items or len(payload.items) > MAX_LABEL_ITEMS:
        raise HttpError(400, f"Provide between 1 and {MAX_LABEL_ITEMS} items.")
    cfg = svc.get_pos_settings(request.workspace)
    by_id = {
        i.id: i
        for i in CollectionItem.objects.filter(
            workspace=request.workspace, id__in=[p.item_id for p in payload.items]
        )
    }
    cipher = cfg.cost_cipher if payload.include_cost else None
    # Same item with different copies counts: expand in order, honoring the per-item copy count.
    expanded: list[dict[str, Any]] = []
    for p in payload.items:
        item = by_id.get(p.item_id)
        if item is None:
            raise HttpError(404, f"Item {p.item_id} not found in this vault.")
        data = svc.label_item_data(
            item, asking=str(p.asking_price) if p.asking_price is not None else None,
            include_cost=payload.include_cost,
        )
        expanded.extend([data] * max(1, min(p.copies, 99)))
    try:
        if fmt == "ZPL":
            body = render_zpl(size, expanded, cipher=cipher).encode("utf-8")
            resp = HttpResponse(body, content_type="text/plain; charset=utf-8")
            resp["Content-Disposition"] = 'attachment; filename="labels.zpl"'
        else:
            resp = HttpResponse(render_pdf(size, expanded, cipher=cipher), content_type="application/pdf")
            resp["Content-Disposition"] = 'attachment; filename="labels.pdf"'
    except (LabelError, CipherError) as exc:
        raise HttpError(400, str(exc)) from exc
    # Plaintext cost is never logged; only the count and format.
    record_audit_event(
        action="pos.labels.rendered",
        actor=request.user,
        target_model="CollectionItem",
        workspace_id=request.workspace.id,
        diff={"labels": len(expanded), "size": size, "format": fmt, "include_cost": payload.include_cost},
        request=request,
    )
    return resp


# ---------------------------------------------------------------------------
# Staff PINs & audit log
# ---------------------------------------------------------------------------


class StaffOut(Schema):
    id: UUID
    display_name: str
    role: str
    is_active: bool


class StaffIn(Schema):
    display_name: str
    pin: str
    role: str = "STAFF"


class StaffPatch(Schema):
    display_name: str | None = None
    pin: str | None = None
    role: str | None = None
    is_active: bool | None = None


class VerifyPinIn(Schema):
    pin: str
    staff_id: UUID | None = None


class VerifyPinOut(Schema):
    staff_id: UUID
    display_name: str
    role: str
    staff_token: str


def _staff_error(exc: staff_svc.StaffError) -> HttpError:
    return HttpError(exc.status, str(exc))


@pos_router.get("/staff", response=list[StaffOut])
def list_staff(request):
    _gate(request, "Staff PIN sign-in")
    return list(StaffPinProfile.objects.filter(workspace=request.workspace, is_active=True))


@pos_router.post("/staff", response={201: StaffOut})
def create_staff(request, payload: StaffIn):
    _gate_owner(request, "Staff PIN sign-in")
    try:
        staff = staff_svc.create_staff(
            request.workspace, display_name=payload.display_name, pin=payload.pin, role=payload.role
        )
    except staff_svc.StaffError as exc:
        raise _staff_error(exc) from exc
    record_audit_event(
        action="pos.staff.created",
        actor=request.user,
        target_model="StaffPinProfile",
        target_id=str(staff.id),
        workspace_id=request.workspace.id,
        diff={"display_name": staff.display_name, "role": staff.role},
        request=request,
    )
    return Status(201, staff)


@pos_router.post("/staff/verify-pin", response=VerifyPinOut)
def verify_pin(request, payload: VerifyPinIn):
    _gate(request, "Staff PIN sign-in")
    enforce_rate_limit(request, "pos_pin", identifier=str(request.workspace.id), limit=30, window_seconds=60)
    try:
        staff = staff_svc.verify_pin(request.workspace, payload.pin, staff_id=payload.staff_id)
    except staff_svc.StaffError as exc:
        raise _staff_error(exc) from exc
    staff_svc.log_staff_action(request.workspace, staff, action="pos.staff_signin", target_id=staff.id)
    return VerifyPinOut(
        staff_id=staff.id,
        display_name=staff.display_name,
        role=staff.role,
        staff_token=staff_svc.issue_staff_token(staff),
    )


@pos_router.patch("/staff/{staff_id}", response=StaffOut)
def update_staff(request, staff_id: UUID, payload: StaffPatch):
    _gate_owner(request, "Staff PIN sign-in")
    staff = get_object_or_404(StaffPinProfile, id=staff_id, workspace=request.workspace)
    data = payload.dict(exclude_unset=True)
    try:
        if data.get("display_name") is not None:
            if not data["display_name"].strip():
                raise staff_svc.StaffError("Display name is required.")
            staff.display_name = data["display_name"].strip()[:80]
        if data.get("role") is not None:
            if data["role"] not in StaffPinProfile.Role.values:
                raise staff_svc.StaffError("Invalid role.")
            staff.role = data["role"]
        if data.get("is_active") is not None:
            staff.is_active = data["is_active"]
        staff.save(update_fields=["display_name", "role", "is_active"])
        if data.get("pin") is not None:
            staff_svc.set_pin(staff, data["pin"])
    except staff_svc.StaffError as exc:
        raise _staff_error(exc) from exc
    record_audit_event(
        action="pos.staff.updated",
        actor=request.user,
        target_model="StaffPinProfile",
        target_id=str(staff.id),
        workspace_id=request.workspace.id,
        diff={k: v for k, v in data.items() if k != "pin"} | ({"pin_reset": True} if "pin" in data else {}),
        request=request,
    )
    return staff


class AuditIn(Schema):
    action: str
    target_id: str = ""
    before: Any = None
    after: Any = None


class AuditOut(Schema):
    id: UUID
    staff_id: UUID | None
    staff_name: str
    action: str
    target_id: str
    diff_json: dict[str, Any]
    created_at: str


def _audit_out(row: StaffAuditLog) -> AuditOut:
    return AuditOut(
        id=row.id,
        staff_id=row.staff_id,
        staff_name=row.staff_name,
        action=row.action,
        target_id=row.target_id,
        diff_json=row.diff_json,
        created_at=row.created_at.isoformat(),
    )


@pos_router.post("/audit", response={201: AuditOut})
def append_audit(request, payload: AuditIn):
    """Append a PIN-attributed audit entry (price override, inventory edit, buy-desk action)."""
    _gate(request, "Staff audit trail")
    staff = staff_svc.staff_from_request(request)
    if staff is None:
        raise HttpError(401, "A valid staff PIN sign-in (X-Staff-Token) is required.")
    if not ACTION_RE.match(payload.action) or len(payload.action) > 80:
        raise HttpError(400, "Invalid action name.")
    row = staff_svc.log_staff_action(
        request.workspace,
        staff,
        action=payload.action,
        target_id=payload.target_id,
        before=payload.before,
        after=payload.after,
    )
    return Status(201, _audit_out(row))


@pos_router.get("/audit", response=list[AuditOut])
def list_audit(request, staff_id: UUID | None = None, action: str | None = None, limit: int = 100):
    _gate_owner(request, "Staff audit trail")
    qs = StaffAuditLog.objects.filter(workspace=request.workspace)
    if staff_id:
        qs = qs.filter(staff_id=staff_id)
    if action:
        qs = qs.filter(action=action)
    return [_audit_out(r) for r in qs[: max(1, min(limit, 500))]]


# ---------------------------------------------------------------------------
# Transactions: idempotent offline sync, review, receipts
# ---------------------------------------------------------------------------


class SyncIn(Schema):
    transactions: list[dict[str, Any]]
    override_reason: str | None = None


class TxOut(Schema):
    id: UUID
    client_tx_id: UUID
    status: str
    staff_name: str
    state_code: str
    subtotal: str
    tax_amount: str
    surcharge_amount: str
    trade_in_credit: str
    total: str
    tenders: list[dict[str, Any]]
    flags: list[str]
    offline: bool
    synced_at: str
    lines: list[dict[str, Any]]


def _tx_out(tx: PosTransaction) -> TxOut:
    return TxOut(
        id=tx.id,
        client_tx_id=tx.client_tx_id,
        status=tx.status,
        staff_name=tx.staff.display_name if tx.staff_id else "",
        state_code=tx.state_code,
        subtotal=str(tx.subtotal),
        tax_amount=str(tx.tax_amount),
        surcharge_amount=str(tx.surcharge_amount),
        trade_in_credit=str(tx.trade_in_credit),
        total=str(tx.total),
        tenders=tx.tenders_json,
        flags=tx.flags,
        offline=tx.offline,
        synced_at=tx.synced_at.isoformat(),
        lines=[
            {
                "item_id": str(ln.item_id) if ln.item_id else None,
                "sku": ln.sku,
                "description": ln.description,
                "tax_class": ln.tax_class,
                "quantity": ln.quantity,
                "unit_price": str(ln.unit_price),
                "line_total": str(ln.line_total),
                "conflict": ln.conflict,
            }
            for ln in tx.lines.all()
        ],
    )


@pos_router.post("/transactions/sync", response=dict[str, Any])
def sync_transactions(request, payload: SyncIn):
    """Idempotent batch sync: duplicates (same `client_tx_id`) return the stored transaction unchanged."""
    _gate(request, "Point of Sale")
    if not payload.transactions or len(payload.transactions) > svc.MAX_SYNC_BATCH:
        raise HttpError(400, f"Send between 1 and {svc.MAX_SYNC_BATCH} transactions per sync.")
    results = [
        svc.process_sync_transaction(request, tx, override_reason=payload.override_reason)
        for tx in payload.transactions
    ]
    return {"results": results}


@pos_router.get("/transactions", response=list[TxOut])
def list_transactions(request, status: str | None = None, limit: int = 50):
    _gate(request, "Point of Sale")
    qs = PosTransaction.objects.filter(workspace=request.workspace).select_related("staff").prefetch_related("lines")
    if status:
        qs = qs.filter(status=status)
    return [_tx_out(t) for t in qs[: max(1, min(limit, 200))]]


class ResolveIn(Schema):
    note: str = ""


@pos_router.post("/transactions/{tx_id}/resolve", response=TxOut)
@transaction.atomic
def resolve_transaction(request, tx_id: UUID, payload: ResolveIn):
    """Manager/owner sign-off on a `NEEDS_REVIEW` transaction (offline double-sell, tax mismatch...)."""
    _gate(request, "Point of Sale")
    tx = get_object_or_404(
        PosTransaction.objects.select_related("staff").prefetch_related("lines"),
        id=tx_id,
        workspace=request.workspace,
    )
    staff = staff_svc.staff_from_request(request)
    owner_ok = request.workspace.owner_id == request.user.id
    if not (owner_ok or (staff is not None and staff.role == StaffPinProfile.Role.MANAGER)):
        raise HttpError(403, "Only the vault Owner or a signed-in Manager can resolve a transaction.")
    if tx.status != PosTransaction.Status.NEEDS_REVIEW:
        raise HttpError(409, "Transaction does not need review.")
    tx.status = PosTransaction.Status.RESOLVED
    tx.save(update_fields=["status"])
    staff_svc.log_staff_action(
        request.workspace,
        staff,
        action="pos.transaction_resolved",
        target_id=tx.id,
        before=PosTransaction.Status.NEEDS_REVIEW,
        after=PosTransaction.Status.RESOLVED,
        extra={"note": payload.note[:300], "resolved_by_user": request.user.email},
    )
    return _tx_out(tx)


@pos_router.get("/transactions/{tx_id}/receipt")
def transaction_receipt(request, tx_id: UUID):
    _gate(request, "Point of Sale")
    tx = get_object_or_404(
        PosTransaction.objects.select_related("staff", "workspace").prefetch_related("lines"),
        id=tx_id,
        workspace=request.workspace,
    )
    resp = HttpResponse(
        render_receipt_pdf(tx, svc.get_pos_settings(request.workspace)), content_type="application/pdf"
    )
    resp["Content-Disposition"] = f'inline; filename="receipt-{str(tx.client_tx_id)[:8]}.pdf"'
    return resp


# ---------------------------------------------------------------------------
# TV spot board
# ---------------------------------------------------------------------------


class TvBoardIn(Schema):
    title: str | None = None
    theme: str | None = None
    spread_rules: list[dict[str, Any]] | None = None


class TvBoardOut(Schema):
    id: UUID
    public_token: str
    title: str
    theme: str
    spread_rules: list[dict[str, Any]]
    public_path: str


def _board_out(board: TvBoardConfig) -> TvBoardOut:
    return TvBoardOut(
        id=board.id,
        public_token=board.public_token,
        title=board.title,
        theme=board.theme,
        spread_rules=board.spread_rules_json,
        public_path=f"/tv-board?board_id={board.public_token}",
    )


def _apply_board(board: TvBoardConfig, payload: TvBoardIn) -> None:
    data = payload.dict(exclude_unset=True)
    if data.get("title") is not None:
        board.title = data["title"].strip()[:120] or board.title
    if data.get("theme") is not None:
        if data["theme"] not in {"dark", "light"}:
            raise HttpError(400, "theme must be dark or light.")
        board.theme = data["theme"]
    if data.get("spread_rules") is not None:
        try:
            board.spread_rules_json = svc.validate_spread_rules(data["spread_rules"])
        except svc.PosValidationError as exc:
            raise HttpError(400, str(exc)) from exc


@pos_router.get("/tv-boards", response=list[TvBoardOut])
def list_boards(request):
    _gate(request, "The Live Shop TV Board")
    return [_board_out(b) for b in TvBoardConfig.objects.filter(workspace=request.workspace)]


@pos_router.post("/tv-boards", response={201: TvBoardOut})
def create_board(request, payload: TvBoardIn):
    _gate_owner(request, "The Live Shop TV Board")
    if TvBoardConfig.objects.filter(workspace=request.workspace).count() >= 5:
        raise HttpError(400, "A vault supports at most 5 TV boards.")
    board = TvBoardConfig(workspace=request.workspace)
    _apply_board(board, payload)
    board.save()
    return Status(201, _board_out(board))


@pos_router.patch("/tv-boards/{board_id}", response=TvBoardOut)
def update_board(request, board_id: UUID, payload: TvBoardIn):
    _gate_owner(request, "The Live Shop TV Board")
    board = get_object_or_404(TvBoardConfig, id=board_id, workspace=request.workspace)
    _apply_board(board, payload)
    board.save()
    return _board_out(board)


@pos_router.post("/tv-boards/{board_id}/rotate-token", response=TvBoardOut)
def rotate_board_token(request, board_id: UUID):
    """Revoke a leaked public link by issuing a new token."""
    _gate_owner(request, "The Live Shop TV Board")
    board = get_object_or_404(TvBoardConfig, id=board_id, workspace=request.workspace)
    from .models import _new_token

    board.public_token = _new_token()
    board.save(update_fields=["public_token", "updated_at"])
    return _board_out(board)


@pos_router.delete("/tv-boards/{board_id}", response={204: None})
def delete_board(request, board_id: UUID):
    _gate_owner(request, "The Live Shop TV Board")
    get_object_or_404(TvBoardConfig, id=board_id, workspace=request.workspace).delete()
    return Status(204, None)


@pos_router.get("/tv-board/{token}", auth=None, response=dict[str, Any])
def public_tv_board(request, token: str):
    """Unauthenticated, token-scoped display feed: spot, GSR and shop spreads only."""
    enforce_rate_limit(request, "tv_board_public", limit=120, window_seconds=60)
    board = (
        TvBoardConfig.objects.select_related("workspace__owner").filter(public_token=token[:64]).first()
    )
    if board is None or not has_dealer_suite(board.workspace.owner):
        raise HttpError(404, "Board not found.")
    return svc.tv_board_payload(board.title, board.theme, board.spread_rules_json)
