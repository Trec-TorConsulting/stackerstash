from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import transaction
from django.shortcuts import get_object_or_404
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, require_editor
from apps.accounts.models import User
from apps.catalog.models import CollectionItem

from . import engine, wantlist
from .entitlements import (
    assert_can_create_album,
    assert_can_enable_want_alerts,
    assert_can_use_what_if,
)
from .models import AlbumSlotAssignment, RegistryTemplate, UserAlbumSet, WantListItem
from .seeding import seed_registry_templates

registry_router = Router(tags=["Registry"], auth=WorkspaceAuth())
wantlist_router = Router(tags=["Want-List"], auth=WorkspaceAuth())

MAX_CUSTOM_SLOTS = 500
MAX_WANT_ITEMS_PER_BULK = 1000
ALLOWED_CRITERIA_KEYS = {
    "category",
    "year",
    "year_min",
    "year_max",
    "mint_mark",
    "denomination",
    "keywords_any",
    "exclude_keywords",
    "card_set",
    "card_number",
}


# ---------------------------------------------------------------------------
# Schemas
# ---------------------------------------------------------------------------


class TemplateOut(Schema):
    id: UUID
    slug: str
    name: str
    category: str
    subcategory: str = ""
    description: str
    is_official: bool
    slot_count: int
    key_date_count: int = 0


class SlotDefOut(Schema):
    position: int
    label: str
    weight: float
    is_key_date: bool
    slot_tier: str = "COMMON"
    match_criteria: dict[str, Any]


class TemplateDetailOut(TemplateOut):
    slots: list[SlotDefOut]


class TemplateSuggestionOut(Schema):
    template_id: UUID
    slug: str
    name: str
    category: str
    subcategory: str
    description: str
    matched_count: int
    slot_count: int
    completion_pct: float
    sample_titles: list[str]


class CustomSlotIn(Schema):
    label: str
    match_criteria: dict[str, Any] = {}
    weight: float = 1.0
    is_key_date: bool = False


class AlbumCreateIn(Schema):
    name: str = ""
    template_id: UUID | None = None
    custom_slots: list[CustomSlotIn] | None = None
    auto_match: bool = True


class AlbumPatchIn(Schema):
    name: str | None = None
    custom_slots: list[CustomSlotIn] | None = None


class SlotItemOut(Schema):
    id: UUID | None = None
    title: str
    year: str = ""
    mint_mark: str = ""
    grading_service: str = "NONE"
    grade: str = ""
    is_slab: bool = False
    is_raw: bool = True
    badges: list[str] = []
    thumbnail_url: str | None = None


class SlotOut(Schema):
    position: int
    label: str
    weight: float
    is_key_date: bool
    slot_tier: str = "COMMON"
    status: str
    manual_override: bool
    item: SlotItemOut | None = None
    grade_points: float
    bonus: float
    slot_score: float
    score_label: str
    has_grade: bool
    market_value: str | None = None


class SummaryOut(Schema):
    total_slots: int
    owned_slots: int
    missing_slots: int
    completion_pct: float
    average_grade: float
    total_score: float
    grading_services: dict[str, int]


class AlbumOut(Schema):
    id: UUID
    name: str
    template_id: UUID | None
    template_slug: str | None
    category: str | None
    is_custom: bool
    summary: SummaryOut
    created_at: datetime


class AlbumDetailOut(AlbumOut):
    slots: list[SlotOut]


class AssignSlotIn(Schema):
    item_id: UUID | None = None


class CandidateOut(Schema):
    item: SlotItemOut
    specificity: int
    grade_points: float


class WhatIfIn(Schema):
    slot_position: int | None = None
    title: str = ""
    year: str = ""
    mint_mark: str = ""
    denomination: str = ""
    series: str = ""
    variety: str = ""
    card_number: str = ""
    grading_service: str = "NONE"
    grade: str = ""
    cac: bool = False
    epq: bool = False
    cost: Decimal = Decimal("0")
    sell_replaced: bool = True


class WhatIfOut(Schema):
    slot_position: int
    slot_label: str
    replaces_item_id: UUID | None
    is_upgrade: bool
    is_new_slot: bool
    improves_set: bool
    current: SummaryOut
    projected: SummaryOut
    score_delta: float
    completion_delta: float
    average_grade_delta: float
    grade_gain: float
    candidate_score_label: str
    cost: str
    credit: str
    net_cost_delta: str
    persisted: bool


class WantItemIn(Schema):
    title_query: str
    max_price: Decimal | None = None
    min_grade: str = ""
    grading_service: str = ""
    auto_alert: bool = False
    notes: str = ""


class WantItemPatch(Schema):
    title_query: str | None = None
    max_price: Decimal | None = None
    min_grade: str | None = None
    grading_service: str | None = None
    auto_alert: bool | None = None
    notes: str | None = None
    is_fulfilled: bool | None = None


class WantItemOut(Schema):
    id: UUID
    title_query: str
    max_price: Decimal | None
    min_grade: str
    grading_service: str
    auto_alert: bool
    source_album_id: UUID | None
    source_position: int | None
    notes: str
    is_fulfilled: bool
    last_checked_at: datetime | None
    last_alert_at: datetime | None
    last_match_title: str
    last_match_price: Decimal | None
    last_match_url: str
    created_at: datetime


class AddMissingIn(Schema):
    album_id: UUID


class AddMissingOut(Schema):
    created: int
    skipped: int
    items: list[WantItemOut]


class TradeItemOut(Schema):
    id: UUID
    title: str
    year: str
    mint_mark: str
    grading_service: str
    grade: str
    status: str
    quantity: int
    estimated_value: str | None


class TradeExportOut(Schema):
    format: str
    filename: str
    content_type: str
    content: str


# ---------------------------------------------------------------------------
# Registry helpers
# ---------------------------------------------------------------------------


def _ensure_templates() -> None:
    from .seed_data import TEMPLATES

    expected = {spec["slug"] for spec in TEMPLATES}
    existing = set(RegistryTemplate.objects.values_list("slug", flat=True))
    needs_subcategory = RegistryTemplate.objects.filter(is_official=True, subcategory="").exists()
    if not expected.issubset(existing) or needs_subcategory:
        seed_registry_templates()


def _template_out(
    t: RegistryTemplate,
    slot_count: int | None = None,
    key_date_count: int | None = None,
) -> TemplateOut:
    return TemplateOut(
        id=t.id,
        slug=t.slug,
        name=t.name,
        category=t.category,
        subcategory=t.subcategory,
        description=t.description,
        is_official=t.is_official,
        slot_count=slot_count if slot_count is not None else t.slots.count(),
        key_date_count=(
            key_date_count if key_date_count is not None else t.slots.filter(is_key_date=True).count()
        ),
    )


def _get_album(request, album_id: UUID) -> UserAlbumSet:
    return get_object_or_404(
        UserAlbumSet.objects.select_related("template"), id=album_id, workspace=request.workspace
    )


def _album_out(album: UserAlbumSet, evaluation: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": album.id,
        "name": album.name,
        "template_id": album.template_id,
        "template_slug": album.template.slug if album.template_id else None,
        "category": album.template.category if album.template_id else None,
        "is_custom": album.template_id is None,
        "summary": evaluation["summary"],
        "created_at": album.created_at,
    }


def _clean_custom_slots(slots: list[CustomSlotIn]) -> list[dict[str, Any]]:
    if not slots:
        raise HttpError(400, "A custom album needs at least one slot.")
    if len(slots) > MAX_CUSTOM_SLOTS:
        raise HttpError(400, f"Custom albums are limited to {MAX_CUSTOM_SLOTS} slots.")
    out: list[dict[str, Any]] = []
    for idx, slot in enumerate(slots, start=1):
        label = (slot.label or "").strip()[:200]
        if not label:
            raise HttpError(400, f"Slot {idx} needs a label.")
        if not (0 < slot.weight <= 10):
            raise HttpError(400, f"Slot {idx} weight must be between 0 and 10.")
        criteria = {k: v for k, v in (slot.match_criteria or {}).items() if k in ALLOWED_CRITERIA_KEYS}
        for k in ("year", "year_min", "year_max"):
            if k in criteria:
                try:
                    criteria[k] = int(criteria[k])
                except (TypeError, ValueError) as exc:
                    raise HttpError(400, f"Slot {idx} has an invalid {k}.") from exc
        for k in ("keywords_any", "exclude_keywords"):
            if k in criteria:
                vals = criteria[k] if isinstance(criteria[k], list) else [criteria[k]]
                criteria[k] = [str(v).strip().lower()[:60] for v in vals if str(v).strip()][:20]
        for k in ("mint_mark", "denomination", "card_set", "card_number", "category"):
            if k in criteria:
                criteria[k] = str(criteria[k]).strip()[:60]
        if not criteria:
            # Label-only slot: match on the label's words so the grid can still auto-fill.
            criteria = {"keywords_any": [label.lower()]}
        out.append(
            {
                "position": idx,
                "label": label,
                "match_criteria": criteria,
                "weight": float(slot.weight),
                "is_key_date": bool(slot.is_key_date),
            }
        )
    return out


def _item_summary(item: CollectionItem) -> dict[str, Any]:
    sc = engine.score_item(item)
    return {
        "id": item.id,
        "title": item.title,
        "year": item.year,
        "mint_mark": item.mint_mark,
        "grading_service": item.grading_service or "NONE",
        "grade": item.grade,
        "is_slab": not sc.is_raw,
        "is_raw": sc.is_raw,
        "badges": sc.badges,
        "thumbnail_url": engine._thumb_url(item),
    }


# ---------------------------------------------------------------------------
# Registry endpoints
# ---------------------------------------------------------------------------


@registry_router.get("/templates", response=list[TemplateOut])
def list_templates(request):
    from django.db.models import Count, Q

    _ensure_templates()
    qs = RegistryTemplate.objects.annotate(
        slot_count=Count("slots"),
        key_date_count=Count("slots", filter=Q(slots__is_key_date=True)),
    )
    ordered = sorted(qs, key=lambda t: (t.name or "").strip().lower())
    return [_template_out(t, t.slot_count, t.key_date_count) for t in ordered]


@registry_router.get("/templates/suggestions", response=list[TemplateSuggestionOut])
def list_template_suggestions(request, limit: int = 6):
    _ensure_templates()
    capped = max(1, min(int(limit), 12))
    return engine.suggest_templates_for_workspace(request.workspace, limit=capped)


@registry_router.get("/templates/{template_id}", response=TemplateDetailOut)
def get_template(request, template_id: UUID):
    _ensure_templates()
    t = get_object_or_404(RegistryTemplate, id=template_id)
    slot_rows = list(t.slots.all())
    slots = [
        SlotDefOut(
            position=s.position,
            label=s.label,
            weight=float(s.weight),
            is_key_date=s.is_key_date,
            slot_tier=s.slot_tier,
            match_criteria=s.match_criteria_json or {},
        )
        for s in slot_rows
    ]
    key_count = sum(1 for s in slot_rows if s.is_key_date)
    return TemplateDetailOut(**_template_out(t, len(slot_rows), key_count).dict(), slots=slots)


@registry_router.get("/sets/", response=list[AlbumOut])
def list_album_sets(request):
    albums = UserAlbumSet.objects.filter(workspace=request.workspace).select_related("template")
    return [_album_out(a, engine.evaluate_album(a, with_thumbs=False)) for a in albums]


@registry_router.post("/sets/", response={201: AlbumDetailOut})
@transaction.atomic
def create_album_set(request, payload: AlbumCreateIn):
    require_editor(request)
    if bool(payload.template_id) == bool(payload.custom_slots):
        raise HttpError(400, "Provide exactly one of template_id or custom_slots.")
    locked = User.objects.select_for_update().get(pk=request.user.pk)
    assert_can_create_album(locked)
    template = None
    custom: list[dict[str, Any]] = []
    if payload.template_id:
        _ensure_templates()
        template = get_object_or_404(RegistryTemplate, id=payload.template_id)
        name = (payload.name or template.name).strip()[:160]
    else:
        custom = _clean_custom_slots(payload.custom_slots or [])
        name = (payload.name or "").strip()[:160]
        if not name:
            raise HttpError(400, "A custom album needs a name.")
    album = UserAlbumSet.objects.create(
        workspace=request.workspace,
        user=request.user,
        template=template,
        name=name,
        custom_slots_json=custom,
    )
    if payload.auto_match:
        engine.auto_match_album(album)
    evaluation = engine.evaluate_album(album)
    return Status(201, {**_album_out(album, evaluation), "slots": evaluation["slots"]})


@registry_router.get("/sets/{album_id}", response=AlbumDetailOut)
def get_album_set(request, album_id: UUID):
    album = _get_album(request, album_id)
    evaluation = engine.evaluate_album(album)
    return {**_album_out(album, evaluation), "slots": evaluation["slots"]}


@registry_router.patch("/sets/{album_id}", response=AlbumDetailOut)
@transaction.atomic
def update_album_set(request, album_id: UUID, payload: AlbumPatchIn):
    require_editor(request)
    album = _get_album(request, album_id)
    data = payload.dict(exclude_unset=True)
    if "name" in data:
        name = (data["name"] or "").strip()[:160]
        if not name:
            raise HttpError(400, "name cannot be blank.")
        album.name = name
    if "custom_slots" in data and data["custom_slots"] is not None:
        if album.template_id:
            raise HttpError(400, "Only custom albums can edit their slots.")
        album.custom_slots_json = _clean_custom_slots(payload.custom_slots or [])
        valid = {s["position"] for s in album.slot_definitions()}
        album.assignments.exclude(position__in=valid).delete()
    album.save()
    evaluation = engine.evaluate_album(album)
    return {**_album_out(album, evaluation), "slots": evaluation["slots"]}


@registry_router.delete("/sets/{album_id}", response={204: None})
def delete_album_set(request, album_id: UUID):
    require_editor(request)
    _get_album(request, album_id).delete()
    return Status(204, None)


@registry_router.post("/sets/{album_id}/auto-match", response=AlbumDetailOut)
def auto_match_album_set(request, album_id: UUID):
    require_editor(request)
    album = _get_album(request, album_id)
    engine.auto_match_album(album)
    evaluation = engine.evaluate_album(album)
    return {**_album_out(album, evaluation), "slots": evaluation["slots"]}


@registry_router.put("/sets/{album_id}/slots/{position}", response=AlbumDetailOut)
@transaction.atomic
def assign_album_slot(request, album_id: UUID, position: int, payload: AssignSlotIn):
    """Manually pin an item to a slot (or clear it with `item_id: null`); pins survive auto-match."""
    require_editor(request)
    album = _get_album(request, album_id)
    slot = next((s for s in album.slot_definitions() if s["position"] == position), None)
    if slot is None:
        raise HttpError(404, "Slot not found.")
    item = None
    if payload.item_id is not None:
        item = get_object_or_404(
            CollectionItem,
            id=payload.item_id,
            workspace=request.workspace,
            status__in=engine.MATCHABLE_STATUSES,
        )
        album.assignments.filter(item=item).exclude(position=position).delete()
    AlbumSlotAssignment.objects.update_or_create(
        album_set=album,
        position=position,
        defaults={"slot_id": slot["slot_id"], "item": item, "manual_override": True},
    )
    evaluation = engine.evaluate_album(album)
    return {**_album_out(album, evaluation), "slots": evaluation["slots"]}


@registry_router.delete("/sets/{album_id}/slots/{position}", response=AlbumDetailOut)
def reset_album_slot(request, album_id: UUID, position: int):
    """Drop a manual pin and let auto-match decide this slot again."""
    require_editor(request)
    album = _get_album(request, album_id)
    album.assignments.filter(position=position, manual_override=True).delete()
    engine.auto_match_album(album)
    evaluation = engine.evaluate_album(album)
    return {**_album_out(album, evaluation), "slots": evaluation["slots"]}


@registry_router.get("/sets/{album_id}/slots/{position}/candidates", response=list[CandidateOut])
def list_slot_candidates(request, album_id: UUID, position: int):
    album = _get_album(request, album_id)
    if not any(s["position"] == position for s in album.slot_definitions()):
        raise HttpError(404, "Slot not found.")
    return [
        {"item": _item_summary(item), "specificity": spec, "grade_points": engine.score_item(item).grade_points}
        for item, spec in engine.candidates_for_slot(album, position)[:25]
    ]


@registry_router.post("/sets/{album_id}/what-if", response=WhatIfOut)
def what_if_album_set(request, album_id: UUID, payload: WhatIfIn):
    """Read-only upgrade/acquisition simulation; never writes vault or album data."""
    assert_can_use_what_if(request.user)
    album = _get_album(request, album_id)
    if payload.cost < 0:
        raise HttpError(400, "cost must be >= 0")
    try:
        return engine.simulate_what_if(album, payload.dict())
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc


# ---------------------------------------------------------------------------
# Want-List helpers
# ---------------------------------------------------------------------------


def _want_out(w: WantListItem) -> WantItemOut:
    return WantItemOut(
        id=w.id,
        title_query=w.title_query,
        max_price=w.max_price,
        min_grade=w.min_grade,
        grading_service=w.grading_service,
        auto_alert=w.auto_alert,
        source_album_id=w.source_album_id,
        source_position=w.source_position,
        notes=w.notes,
        is_fulfilled=w.is_fulfilled,
        last_checked_at=w.last_checked_at,
        last_alert_at=w.last_alert_at,
        last_match_title=w.last_match_title,
        last_match_price=w.last_match_price,
        last_match_url=w.last_match_url,
        created_at=w.created_at,
    )


def _validate_want(data: dict[str, Any]) -> None:
    if "title_query" in data:
        data["title_query"] = (data["title_query"] or "").strip()[:200]
        if not data["title_query"]:
            raise HttpError(400, "title_query is required.")
    if "max_price" in data and data["max_price"] is not None and data["max_price"] < 0:
        raise HttpError(400, "max_price must be >= 0")
    if "min_grade" in data:
        data["min_grade"] = (data["min_grade"] or "").strip()[:32]
    if "grading_service" in data:
        svc = (data["grading_service"] or "").strip().upper()
        if svc in ("NONE",):
            svc = ""
        if svc and svc not in CollectionItem.GradingService.values:
            raise HttpError(400, f"Invalid grading_service: {svc}")
        data["grading_service"] = svc
    if "notes" in data:
        data["notes"] = (data["notes"] or "").strip()[:500]


@wantlist_router.get("/", response=list[WantItemOut])
def list_want_items(
    request,
    q: str | None = None,
    alerts_only: bool = False,
    grading_service: str | None = None,
    include_fulfilled: bool = False,
):
    qs = WantListItem.objects.filter(workspace=request.workspace)
    if not include_fulfilled:
        qs = qs.filter(is_fulfilled=False)
    if q:
        qs = qs.filter(title_query__icontains=q.strip())
    if alerts_only:
        qs = qs.filter(auto_alert=True)
    if grading_service:
        qs = qs.filter(grading_service=grading_service.strip().upper())
    return [_want_out(w) for w in qs]


@wantlist_router.post("/", response={201: WantItemOut})
@transaction.atomic
def create_want_item(request, payload: WantItemIn):
    require_editor(request)
    data = payload.dict()
    _validate_want(data)
    if data["auto_alert"]:
        assert_can_enable_want_alerts(request.user)
        if data["max_price"] is None:
            raise HttpError(400, "A max_price target is required to enable alerts.")
    want = WantListItem.objects.create(workspace=request.workspace, user=request.user, **data)
    want.refresh_from_db()
    return Status(201, _want_out(want))


@wantlist_router.post("/add-missing-slots", response={201: AddMissingOut})
@transaction.atomic
def add_missing_slots(request, payload: AddMissingIn):
    """Create a Want-List entry for every empty slot of an album (idempotent per album slot)."""
    require_editor(request)
    album = _get_album(request, payload.album_id)
    evaluation = engine.evaluate_album(album, with_thumbs=False)
    missing = [s for s in evaluation["slots"] if s["status"] == "MISSING"]
    if len(missing) > MAX_WANT_ITEMS_PER_BULK:
        raise HttpError(400, "Too many missing slots to add at once.")
    existing = set(
        WantListItem.objects.filter(source_album=album, is_fulfilled=False).values_list(
            "source_position", flat=True
        )
    )
    created: list[WantListItem] = []
    skipped = 0
    for slot in missing:
        if slot["position"] in existing:
            skipped += 1
            continue
        created.append(
            WantListItem(
                workspace=request.workspace,
                user=request.user,
                title_query=slot["label"][:200],
                auto_alert=False,
                source_album=album,
                source_position=slot["position"],
                notes=f"From album: {album.name}"[:500],
            )
        )
    WantListItem.objects.bulk_create(created)
    return Status(201, {"created": len(created), "skipped": skipped, "items": [_want_out(w) for w in created]})


@wantlist_router.get("/trade-list", response=list[TradeItemOut])
def get_trade_list(request):
    return wantlist.trade_list_rows(request.workspace)


@wantlist_router.get("/trade-list/export", response=TradeExportOut)
def export_trade_list(request, format: str = "csv"):
    fmt = (format or "csv").lower()
    if fmt not in {"csv", "text"}:
        raise HttpError(400, "format must be csv or text")
    if fmt == "csv":
        return {
            "format": "csv",
            "filename": "trade-list.csv",
            "content_type": "text/csv",
            "content": wantlist.trade_list_csv(request.workspace),
        }
    return {
        "format": "text",
        "filename": "trade-list.txt",
        "content_type": "text/plain",
        "content": wantlist.trade_list_text(request.workspace),
    }


def _get_want(request, item_id: UUID) -> WantListItem:
    return get_object_or_404(WantListItem, id=item_id, workspace=request.workspace)


@wantlist_router.patch("/{item_id}", response=WantItemOut)
@transaction.atomic
def update_want_item(request, item_id: UUID, payload: WantItemPatch):
    require_editor(request)
    want = _get_want(request, item_id)
    data = payload.dict(exclude_unset=True)
    _validate_want(data)
    new_alert = data.get("auto_alert", want.auto_alert)
    if data.get("auto_alert") and not want.auto_alert:
        assert_can_enable_want_alerts(request.user)
    if new_alert and data.get("max_price", want.max_price) is None:
        raise HttpError(400, "A max_price target is required to enable alerts.")
    for field, value in data.items():
        setattr(want, field, value)
    if any(k in data for k in ("title_query", "max_price", "min_grade", "grading_service")):
        want.last_match_url = ""
        want.last_match_title = ""
        want.last_match_price = None
    want.save()
    want.refresh_from_db()
    return _want_out(want)


@wantlist_router.delete("/{item_id}", response={204: None})
def delete_want_item(request, item_id: UUID):
    require_editor(request)
    _get_want(request, item_id).delete()
    return Status(204, None)
