"""Public / unlisted showcase links: owner CRUD, strict public allowlist serializer, inquiry relay."""

import html
import re
import secrets
from datetime import datetime
from decimal import Decimal
from typing import Any
from uuid import UUID

from django.db import IntegrityError, transaction
from django.db.models import F, Q
from django.shortcuts import get_object_or_404
from django.utils import timezone
from ninja import Router, Schema, Status
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth, enforce_rate_limit, require_editor
from apps.accounts.email import send_email
from apps.accounts.models import PlanLimitExceeded, PlanTier, User, get_user_entitlement_status
from config.media_signing import build_signed_media_url

from .models import CollectionItem, Container, ItemPhoto, PublicShowcase, ShowcaseInquiry

showcase_router = Router(tags=["Showcases"], auth=WorkspaceAuth())
public_showcase_router = Router(tags=["Public Showcase"], auth=None)

FREE_ACTIVE_SHOWCASE_LIMIT = 1
MAX_PUBLIC_ITEMS = 500
MAX_TITLE = 120
MAX_DESCRIPTION = 500
MAX_TAG_LEN = 64
CUSTOM_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{2,62}$")
EMAIL_RE = re.compile(r"^[^@\s<>\"',;]+@[^@\s<>\"',;]+\.[^@\s<>\"',;]{2,}$")
PUBLIC_HIDDEN_STATUSES = (CollectionItem.Status.SOLD, CollectionItem.Status.WISHLIST)
# Photos that may carry paperwork / PII / cert numbers are never public.
PUBLIC_PHOTO_LABELS = (ItemPhoto.Label.OBVERSE, ItemPhoto.Label.REVERSE)
SLAB_PHOTO_LABELS = (
    ItemPhoto.Label.SLAB_FRONT,
    ItemPhoto.Label.SLAB_BACK,
    ItemPhoto.Label.SLAB_LABEL,
)


# ---------------------------------------------------------------------------
# Entitlements
# ---------------------------------------------------------------------------


def _is_free_enforced(ent: dict) -> bool:
    return bool(ent["enforce_tiers"]) and ent["tier"] == PlanTier.FREE


def is_live(showcase: PublicShowcase, *, now: datetime | None = None) -> bool:
    """Active and not past its expiry."""
    now = now or timezone.now()
    return showcase.is_active and (showcase.expires_at is None or showcase.expires_at > now)


def active_showcase_count(owner: User, *, exclude_id=None) -> int:
    now = timezone.now()
    qs = PublicShowcase.objects.filter(workspace__owner=owner, is_active=True).filter(
        Q(expires_at__isnull=True) | Q(expires_at__gt=now)
    )
    if exclude_id is not None:
        qs = qs.exclude(id=exclude_id)
    return qs.count()


def assert_can_activate_showcase(owner: User, *, exclude_id=None) -> None:
    """Free = 1 active showcase; Plus+/Unlimited/Dedicated = unlimited. Raises `PlanLimitExceeded` (402)."""
    ent = get_user_entitlement_status(owner)
    if not _is_free_enforced(ent):
        return
    used = active_showcase_count(owner, exclude_id=exclude_id)
    if used + 1 > FREE_ACTIVE_SHOWCASE_LIMIT:
        raise PlanLimitExceeded(
            detail=(
                f"Your Free plan includes {FREE_ACTIVE_SHOWCASE_LIMIT} active public showcase. "
                "Pause or delete it, or upgrade to Plus for unlimited showcases."
            ),
            limit_type="showcases",
            current_usage=used,
            limit=FREE_ACTIVE_SHOWCASE_LIMIT,
            current_tier=ent["tier"],
        )


def assert_plus_feature(owner: User, *, limit_type: str, detail: str) -> None:
    """Gate Plus+ only extras (custom slug, inquiry relay)."""
    ent = get_user_entitlement_status(owner)
    if _is_free_enforced(ent):
        raise PlanLimitExceeded(
            detail=detail,
            limit_type=limit_type,
            current_usage=0,
            limit=0,
            current_tier=ent["tier"],
        )


# ---------------------------------------------------------------------------
# Management schemas
# ---------------------------------------------------------------------------


class ShowcaseIn(Schema):
    title: str
    description: str = ""
    scope_type: str = PublicShowcase.ScopeType.VAULT
    scope_id_or_tag: str = ""
    slug: str | None = None
    is_active: bool = True
    show_market_value: bool = True
    show_cost_basis: bool = False
    mask_cert_numbers: bool = True
    allow_inquiries: bool = False
    expires_at: datetime | None = None


class ShowcasePatch(Schema):
    title: str | None = None
    description: str | None = None
    scope_type: str | None = None
    scope_id_or_tag: str | None = None
    is_active: bool | None = None
    show_market_value: bool | None = None
    show_cost_basis: bool | None = None
    mask_cert_numbers: bool | None = None
    allow_inquiries: bool | None = None
    expires_at: datetime | None = None


class ShowcaseOut(Schema):
    id: UUID
    slug: str
    public_path: str
    title: str
    description: str
    scope_type: str
    scope_id_or_tag: str
    scope_label: str
    is_active: bool
    is_live: bool
    show_market_value: bool
    show_cost_basis: bool
    mask_cert_numbers: bool
    allow_inquiries: bool
    expires_at: datetime | None
    view_count: int
    inquiry_count: int
    created_at: datetime


def _scope_label(showcase: PublicShowcase) -> str:
    if showcase.scope_type == PublicShowcase.ScopeType.VAULT:
        return "Entire vault"
    if showcase.scope_type == PublicShowcase.ScopeType.TAG:
        return f"Tag: {showcase.scope_id_or_tag}"
    try:
        name = (
            Container.objects.filter(
                id=showcase.scope_id_or_tag, workspace_id=showcase.workspace_id
            )
            .values_list("name", flat=True)
            .first()
        )
    except (ValueError, TypeError):
        name = None
    return f"Container: {name}" if name else "Container (deleted)"


def _showcase_out(showcase: PublicShowcase) -> ShowcaseOut:
    return ShowcaseOut(
        id=showcase.id,
        slug=showcase.slug,
        public_path=f"/s/{showcase.slug}",
        title=showcase.title,
        description=showcase.description,
        scope_type=showcase.scope_type,
        scope_id_or_tag=showcase.scope_id_or_tag,
        scope_label=_scope_label(showcase),
        is_active=showcase.is_active,
        is_live=is_live(showcase),
        show_market_value=showcase.show_market_value,
        show_cost_basis=showcase.show_cost_basis,
        mask_cert_numbers=showcase.mask_cert_numbers,
        allow_inquiries=showcase.allow_inquiries,
        expires_at=showcase.expires_at,
        view_count=showcase.view_count,
        inquiry_count=showcase.inquiries.count(),
        created_at=showcase.created_at,
    )


def _validate_scope(workspace, scope_type: str, scope_value: str) -> str:
    if scope_type not in PublicShowcase.ScopeType.values:
        raise HttpError(400, "Invalid showcase scope type.")
    value = (scope_value or "").strip()
    if scope_type == PublicShowcase.ScopeType.VAULT:
        return ""
    if scope_type == PublicShowcase.ScopeType.TAG:
        if not value or len(value) > MAX_TAG_LEN:
            raise HttpError(400, "A tag of 1-64 characters is required for tag showcases.")
        return value
    try:
        container_id = UUID(value)
    except ValueError as exc:
        raise HttpError(400, "A valid container id is required for container showcases.") from exc
    if not Container.objects.filter(id=container_id, workspace=workspace).exists():
        raise HttpError(404, "Container not found in this vault.")
    return str(container_id)


def _clean_text(value: str, *, label: str, max_len: int, required: bool = False) -> str:
    cleaned = (value or "").strip()
    if required and not cleaned:
        raise HttpError(400, f"{label} is required.")
    if len(cleaned) > max_len:
        raise HttpError(400, f"{label} must be at most {max_len} characters.")
    return cleaned


def _new_slug() -> str:
    for _ in range(10):
        slug = secrets.token_urlsafe(12).lower().replace("_", "x")
        slug = slug.strip("-") or "showcase"
        if len(slug) >= 12 and not PublicShowcase.objects.filter(slug=slug).exists():
            return slug
    raise HttpError(500, "Could not allocate a showcase link. Please retry.")


def _check_expiry(expires_at: datetime | None) -> None:
    if expires_at is not None and expires_at <= timezone.now():
        raise HttpError(400, "expires_at must be in the future.")


def _get_showcase(request, showcase_id: UUID) -> PublicShowcase:
    return get_object_or_404(PublicShowcase, id=showcase_id, workspace=request.workspace)


# ---------------------------------------------------------------------------
# Management endpoints (/api/v1/catalog/showcases/)
# ---------------------------------------------------------------------------


@showcase_router.get("/", response=list[ShowcaseOut])
def list_showcases(request):
    require_editor(request)
    return [_showcase_out(s) for s in PublicShowcase.objects.filter(workspace=request.workspace)]


@showcase_router.post("/", response={201: ShowcaseOut})
@transaction.atomic
def create_showcase(request, payload: ShowcaseIn):
    require_editor(request)
    data = payload.dict()
    owner = User.objects.select_for_update().get(pk=request.workspace.owner_id)
    title = _clean_text(data["title"], label="Title", max_len=MAX_TITLE, required=True)
    description = _clean_text(data["description"], label="Description", max_len=MAX_DESCRIPTION)
    scope_value = _validate_scope(request.workspace, data["scope_type"], data["scope_id_or_tag"])
    _check_expiry(data["expires_at"])

    custom_slug = (data["slug"] or "").strip().lower()
    if custom_slug:
        assert_plus_feature(
            owner,
            limit_type="showcase_custom_slug",
            detail="Custom showcase links require a Plus or Unlimited plan.",
        )
        if not CUSTOM_SLUG_RE.match(custom_slug):
            raise HttpError(400, "Slug must be 3-63 characters: lowercase letters, numbers, hyphens.")
        if PublicShowcase.objects.filter(slug=custom_slug).exists():
            raise HttpError(409, "That showcase link is already taken.")
    if data["allow_inquiries"]:
        assert_plus_feature(
            owner,
            limit_type="showcase_inquiries",
            detail="Inquire / Make Offer requires a Plus or Unlimited plan.",
        )
    if data["is_active"]:
        assert_can_activate_showcase(owner)

    try:
        showcase = PublicShowcase.objects.create(
            workspace=request.workspace,
            created_by=request.user,
            slug=custom_slug or _new_slug(),
            title=title,
            description=description,
            scope_type=data["scope_type"],
            scope_id_or_tag=scope_value,
            is_active=data["is_active"],
            show_market_value=data["show_market_value"],
            show_cost_basis=data["show_cost_basis"],
            mask_cert_numbers=data["mask_cert_numbers"],
            allow_inquiries=data["allow_inquiries"],
            expires_at=data["expires_at"],
        )
    except IntegrityError as exc:
        raise HttpError(409, "That showcase link is already taken.") from exc
    return Status(201, _showcase_out(showcase))


@showcase_router.get("/{showcase_id}", response=ShowcaseOut)
def get_showcase(request, showcase_id: UUID):
    require_editor(request)
    return _showcase_out(_get_showcase(request, showcase_id))


@showcase_router.patch("/{showcase_id}", response=ShowcaseOut)
@transaction.atomic
def update_showcase(request, showcase_id: UUID, payload: ShowcasePatch):
    require_editor(request)
    showcase = _get_showcase(request, showcase_id)
    data = payload.dict(exclude_unset=True)
    owner = User.objects.select_for_update().get(pk=request.workspace.owner_id)

    if "title" in data:
        data["title"] = _clean_text(data["title"] or "", label="Title", max_len=MAX_TITLE, required=True)
    if "description" in data:
        data["description"] = _clean_text(
            data["description"] or "", label="Description", max_len=MAX_DESCRIPTION
        )
    if "scope_type" in data or "scope_id_or_tag" in data:
        scope_type = data.get("scope_type") or showcase.scope_type
        raw_scope = data.get("scope_id_or_tag")
        if raw_scope is None:
            raw_scope = showcase.scope_id_or_tag if scope_type == showcase.scope_type else ""
        data["scope_type"] = scope_type
        data["scope_id_or_tag"] = _validate_scope(request.workspace, scope_type, raw_scope)
    if "expires_at" in data:
        _check_expiry(data["expires_at"])
    if data.get("allow_inquiries") and not showcase.allow_inquiries:
        assert_plus_feature(
            owner,
            limit_type="showcase_inquiries",
            detail="Inquire / Make Offer requires a Plus or Unlimited plan.",
        )
    new_active = data.get("is_active", showcase.is_active)
    new_expiry = data["expires_at"] if "expires_at" in data else showcase.expires_at
    will_be_live = new_active and (new_expiry is None or new_expiry > timezone.now())
    if will_be_live and not is_live(showcase):
        assert_can_activate_showcase(owner, exclude_id=showcase.id)

    for field, value in data.items():
        setattr(showcase, field, value)
    showcase.save()
    return _showcase_out(showcase)


@showcase_router.delete("/{showcase_id}", response={204: None})
def delete_showcase(request, showcase_id: UUID):
    require_editor(request)
    _get_showcase(request, showcase_id).delete()
    return Status(204, None)


# ---------------------------------------------------------------------------
# Public allowlist serializer
# ---------------------------------------------------------------------------


class PublicShowcasePhotoOut(Schema):
    url: str
    thumbnail_url: str | None = None
    variants: dict[str, dict[str, Any]] = {}
    placeholder: str | None = None
    label: str
    is_primary: bool


class PublicShowcaseItemOut(Schema):
    """Strict allowlist. Never add owner, container, location, vendor, notes, or serial fields."""

    id: UUID
    title: str
    category: str
    status: str
    country: str
    year: str
    mint_or_refiner: str
    denomination: str
    series: str
    quantity: int
    metal_type: str
    weight_value: Decimal
    weight_unit: str
    grading_service: str
    grade: str
    cert_number: str
    cert_masked: bool
    mint_mark: str
    variety: str
    photos: list[PublicShowcasePhotoOut]
    # Only populated (set) when the owner opted in; otherwise omitted from the payload.
    market_value_unit: Decimal | None = None
    total_market_value: Decimal | None = None
    purchase_price: Decimal | None = None
    sold_price: Decimal | None = None


class PublicShowcaseOut(Schema):
    slug: str
    title: str
    description: str
    item_count: int
    show_market_value: bool
    show_cost_basis: bool
    mask_cert_numbers: bool
    allow_inquiries: bool
    items: list[PublicShowcaseItemOut]


def mask_cert_number(cert_number: str) -> str:
    """`48291048` -> `****1048`; short values collapse to `****`; blank stays blank."""
    cert = (cert_number or "").strip()
    if not cert:
        return ""
    return f"****{cert[-4:]}" if len(cert) > 4 else "****"


def _container_scope_ids(workspace_id, root_id: UUID) -> set[UUID]:
    children_by_parent: dict[UUID | None, list[UUID]] = {}
    for cid, pid in Container.objects.filter(workspace_id=workspace_id).values_list("id", "parent_id"):
        children_by_parent.setdefault(pid, []).append(cid)
    seen: set[UUID] = set()
    stack = [root_id]
    while stack:
        current = stack.pop()
        if current in seen:
            continue
        seen.add(current)
        stack.extend(children_by_parent.get(current, []))
    return seen


def _showcase_items(showcase: PublicShowcase) -> list[CollectionItem]:
    qs = (
        CollectionItem.objects.filter(workspace_id=showcase.workspace_id)
        .exclude(status__in=PUBLIC_HIDDEN_STATUSES)
        .prefetch_related("photos")
        .order_by("sort_category", "year", "title", "id")
    )
    if showcase.scope_type == PublicShowcase.ScopeType.CONTAINER:
        try:
            root_id = UUID(showcase.scope_id_or_tag)
        except ValueError:
            return []
        qs = qs.filter(container_id__in=_container_scope_ids(showcase.workspace_id, root_id))
        return list(qs[:MAX_PUBLIC_ITEMS])
    if showcase.scope_type == PublicShowcase.ScopeType.TAG:
        wanted = showcase.scope_id_or_tag.strip().lower()
        matched: list[CollectionItem] = []
        for item in qs.iterator(chunk_size=500):
            tags = item.tags if isinstance(item.tags, list) else []
            if any(str(t).strip().lower() == wanted for t in tags):
                matched.append(item)
                if len(matched) >= MAX_PUBLIC_ITEMS:
                    break
        return matched
    return list(qs[:MAX_PUBLIC_ITEMS])


def _public_photo(photo: ItemPhoto) -> PublicShowcasePhotoOut | None:
    if not photo.image or not getattr(photo.image, "name", ""):
        return None
    url = build_signed_media_url(photo.image.name)
    thumb = (
        build_signed_media_url(photo.thumbnail.name)
        if photo.thumbnail and getattr(photo.thumbnail, "name", "")
        else url
    )
    variants = {
        str(tier): {
            "url": build_signed_media_url(meta["path"]),
            "width": int(meta.get("width") or 0),
            "height": int(meta.get("height") or 0),
            "bytes": int(meta.get("bytes") or 0),
        }
        for tier, meta in (photo.variants or {}).items()
        if isinstance(meta, dict) and meta.get("path")
    }
    return PublicShowcasePhotoOut(
        url=url,
        thumbnail_url=thumb or None,
        variants=variants,
        placeholder=photo.placeholder or None,
        label=photo.label,
        is_primary=photo.is_primary,
    )


def _public_item(item: CollectionItem, showcase: PublicShowcase) -> PublicShowcaseItemOut:
    allowed_labels = set(PUBLIC_PHOTO_LABELS)
    if not showcase.mask_cert_numbers:
        allowed_labels.update(SLAB_PHOTO_LABELS)
    photos = sorted(
        (p for p in item.photos.all() if p.label in allowed_labels),
        key=lambda p: (not p.is_primary, p.sort_order, str(p.id)),
    )
    photo_outs = [out for out in (_public_photo(p) for p in photos) if out is not None]
    cert = item.cert_number or ""
    kwargs: dict = dict(
        id=item.id,
        title=item.title,
        category=item.category,
        status=item.status,
        country=item.country,
        year=item.year,
        mint_or_refiner=item.mint_or_refiner,
        denomination=item.denomination,
        series=item.series,
        quantity=item.quantity,
        metal_type=item.metal_type,
        weight_value=item.weight_value,
        weight_unit=item.weight_unit,
        grading_service=item.grading_service,
        grade=item.grade,
        cert_number=mask_cert_number(cert) if showcase.mask_cert_numbers else cert,
        cert_masked=bool(showcase.mask_cert_numbers and cert),
        mint_mark=item.mint_mark,
        variety=item.variety,
        photos=photo_outs,
    )
    if showcase.show_market_value:
        kwargs["market_value_unit"] = item.market_value_unit
        kwargs["total_market_value"] = item.total_market_value
    if showcase.show_cost_basis:
        kwargs["purchase_price"] = item.purchase_price
        kwargs["sold_price"] = item.sold_price
    return PublicShowcaseItemOut(**kwargs)


def _get_live_showcase(slug: str) -> PublicShowcase:
    showcase = (
        PublicShowcase.objects.select_related("workspace", "workspace__owner")
        .filter(slug=(slug or "").strip().lower())
        .first()
    )
    if showcase is None or not is_live(showcase):
        raise HttpError(404, "Showcase not found.")
    return showcase


@public_showcase_router.get(
    "/showcases/{slug}", response=PublicShowcaseOut, exclude_unset=True
)
def get_public_showcase(request, slug: str):
    enforce_rate_limit(request, "showcase_public_view", limit=120, window_seconds=60)
    showcase = _get_live_showcase(slug)
    PublicShowcase.objects.filter(pk=showcase.pk).update(view_count=F("view_count") + 1)
    items = [_public_item(i, showcase) for i in _showcase_items(showcase)]
    return PublicShowcaseOut(
        slug=showcase.slug,
        title=showcase.title,
        description=showcase.description,
        item_count=len(items),
        show_market_value=showcase.show_market_value,
        show_cost_basis=showcase.show_cost_basis,
        mask_cert_numbers=showcase.mask_cert_numbers,
        allow_inquiries=showcase.allow_inquiries,
        items=items,
    )


# ---------------------------------------------------------------------------
# Inquiry relay
# ---------------------------------------------------------------------------


class InquiryIn(Schema):
    item_id: UUID | None = None
    name: str = ""
    email: str
    message: str


class InquiryOut(Schema):
    detail: str


def _one_line(value: str, max_len: int) -> str:
    return re.sub(r"[\r\n\t]+", " ", value or "").strip()[:max_len]


@public_showcase_router.post(
    "/showcases/{slug}/inquire", response={202: InquiryOut}
)
def inquire_showcase(request, slug: str, payload: InquiryIn):
    email = (payload.email or "").strip().lower()
    # Per-IP + per-sender-email, then a coarse per-showcase cap against relay spam.
    enforce_rate_limit(
        request, "showcase_inquire", identifier=email, limit=5, window_seconds=3600
    )
    enforce_rate_limit(
        request,
        "showcase_inquire_slug",
        identifier=(slug or "").strip().lower(),
        limit=30,
        window_seconds=3600,
    )
    showcase = _get_live_showcase(slug)
    if not showcase.allow_inquiries:
        raise HttpError(403, "Inquiries are not enabled for this showcase.")
    if len(email) > 254 or not EMAIL_RE.match(email):
        raise HttpError(400, "A valid email address is required.")
    message = (payload.message or "").strip()
    if not message:
        raise HttpError(400, "Message is required.")
    if len(message) > 2000:
        raise HttpError(400, "Message must be at most 2000 characters.")
    name = _one_line(payload.name, 80)

    item = None
    if payload.item_id is not None:
        in_scope = {i.id: i for i in _showcase_items(showcase)}
        item = in_scope.get(payload.item_id)
        if item is None:
            raise HttpError(404, "Item not found in this showcase.")

    inquiry = ShowcaseInquiry.objects.create(
        showcase=showcase,
        item=item,
        sender_name=name,
        sender_email=email,
        message=message,
    )

    item_line = f"Item: {_one_line(item.title, 200)}\n" if item else ""
    sender_label = name or "A visitor"
    text = (
        f'{sender_label} sent an inquiry about your Stacker Stash showcase "{showcase.title}".\n\n'
        f"{item_line}Reply to: {email}\n\n{message}\n\n"
        "This message was relayed by Stacker Stash. Your email address was not shared with the sender."
    )
    item_html = f"<p><strong>Item:</strong> {html.escape(_one_line(item.title, 200))}</p>" if item else ""
    html_body = (
        f"<p><strong>{html.escape(sender_label)}</strong> sent an inquiry about your showcase "
        f"<strong>{html.escape(showcase.title)}</strong>.</p>"
        f"{item_html}"
        f"<p><strong>Reply to:</strong> {html.escape(email)}</p>"
        f'<blockquote style="white-space:pre-wrap">{html.escape(message)}</blockquote>'
        "<p>This message was relayed by Stacker Stash. Your email address was not shared with the sender.</p>"
    )
    relayed = send_email(
        to=showcase.workspace.owner.email,
        subject=f"Showcase inquiry: {_one_line(showcase.title, 100)}",
        html=html_body,
        text=text,
    )
    if relayed:
        inquiry.relayed = True
        inquiry.save(update_fields=["relayed"])
    return Status(202, InquiryOut(detail="Your message was sent to the collector."))
