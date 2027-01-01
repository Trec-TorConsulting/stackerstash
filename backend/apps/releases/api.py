from __future__ import annotations

import math
from datetime import date, datetime
from uuid import UUID

from django.db.models import Count, F, Max, Q
from ninja import Router, Schema
from ninja.errors import HttpError

from apps.accounts.auth import WorkspaceAuth
from apps.releases.models import ReleaseSource, UpcomingRelease
from apps.releases.services import sync_releases

releases_router = Router(tags=["Releases"], auth=WorkspaceAuth())


class ReleaseOut(Schema):
    id: UUID
    source_slug: str
    source_name: str
    producer_slug: str
    producer_name: str
    title: str
    summary: str
    category: str
    metal: str
    tags: list[str]
    release_date: date | None
    release_date_label: str
    status: str
    mintage_limit: str
    issue_price: str
    source_url: str
    image_url: str
    published_at: datetime | None
    discovered_at: datetime


class ReleaseListOut(Schema):
    items: list[ReleaseOut]
    total: int
    page: int
    page_size: int
    total_pages: int


class ProducerSummaryOut(Schema):
    producer_slug: str
    producer_name: str
    total_count: int
    upcoming_count: int
    released_count: int
    announced_count: int


class ReleaseHighlightsOut(Schema):
    upcoming: list[ReleaseOut]
    announced: list[ReleaseOut]
    last_synced_at: datetime | None


class ReleaseSyncRunOut(Schema):
    id: UUID
    triggered_by: str
    sources_total: int
    sources_succeeded: int
    sources_failed: int
    items_created: int
    items_updated: int
    started_at: datetime
    finished_at: datetime | None


def _serialize_release(obj: UpcomingRelease) -> ReleaseOut:
    return ReleaseOut(
        id=obj.id,
        source_slug=obj.source.slug,
        source_name=obj.source.name,
        producer_slug=obj.producer_slug,
        producer_name=obj.producer_name,
        title=obj.title,
        summary=obj.summary,
        category=obj.category,
        metal=obj.metal,
        tags=list(obj.tags or []),
        release_date=obj.release_date,
        release_date_label=obj.release_date_label,
        status=obj.status,
        mintage_limit=obj.mintage_limit,
        issue_price=obj.issue_price,
        source_url=obj.source_url,
        image_url=obj.image_url,
        published_at=obj.published_at,
        discovered_at=obj.discovered_at,
    )


@releases_router.get("", response=ReleaseListOut)
def list_releases(
    request,
    producer: str | None = None,
    status: str | None = None,
    category: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 24,
):
    """List paginated upcoming, released, and announced releases with filters."""
    qs = UpcomingRelease.objects.select_related("source").all()

    if producer:
        slugs = [s.strip() for s in producer.split(",") if s.strip()]
        if slugs:
            qs = qs.filter(producer_slug__in=slugs)

    if status:
        qs = qs.filter(status=status.strip().lower())

    if category:
        cat = category.strip().lower()
        qs = qs.filter(Q(category=cat) | Q(metal=cat))

    if search:
        q = search.strip()
        if q:
            qs = qs.filter(
                Q(title__icontains=q) | Q(summary__icontains=q) | Q(producer_name__icontains=q)
            )

    qs = qs.order_by(F("release_date").asc(nulls_last=True), "-discovered_at")

    safe_page = max(1, page)
    safe_page_size = max(1, min(page_size, 100))
    total = qs.count()
    total_pages = max(1, math.ceil(total / safe_page_size)) if total else 1
    offset = (safe_page - 1) * safe_page_size
    rows = list(qs[offset : offset + safe_page_size])

    return ReleaseListOut(
        items=[_serialize_release(row) for row in rows],
        total=total,
        page=safe_page,
        page_size=safe_page_size,
        total_pages=total_pages,
    )


@releases_router.get("/producers", response=list[ProducerSummaryOut])
def list_release_producers(request):
    """Return producers with release counts broken down by status."""
    rows = (
        UpcomingRelease.objects.values("producer_slug", "producer_name")
        .annotate(
            total_count=Count("id"),
            upcoming_count=Count("id", filter=Q(status=UpcomingRelease.Status.UPCOMING)),
            released_count=Count("id", filter=Q(status=UpcomingRelease.Status.RELEASED)),
            announced_count=Count("id", filter=Q(status=UpcomingRelease.Status.ANNOUNCED)),
        )
        .order_by("-upcoming_count", "-total_count", "producer_name")
    )
    return [ProducerSummaryOut(**row) for row in rows]


@releases_router.get("/highlights", response=ReleaseHighlightsOut)
def get_release_highlights(request):
    """Return imminent upcoming drops, newly announced items, and last sync timestamp."""
    upcoming = list(
        UpcomingRelease.objects.select_related("source")
        .filter(status=UpcomingRelease.Status.UPCOMING)
        .order_by(F("release_date").asc(nulls_last=True), "-discovered_at")[:6]
    )
    announced = list(
        UpcomingRelease.objects.select_related("source")
        .filter(status__in=[UpcomingRelease.Status.ANNOUNCED, UpcomingRelease.Status.RELEASED])
        .order_by("-discovered_at")[:6]
    )
    last_synced_at = ReleaseSource.objects.aggregate(last=Max("last_synced_at"))["last"]
    return ReleaseHighlightsOut(
        upcoming=[_serialize_release(r) for r in upcoming],
        announced=[_serialize_release(r) for r in announced],
        last_synced_at=last_synced_at,
    )


@releases_router.post("/sync", response=ReleaseSyncRunOut)
def trigger_release_sync(request, source_slug: str | None = None):
    """Admin-only manual trigger for the release ingestion pipeline."""
    if not (request.user.is_staff or request.user.is_superuser):
        raise HttpError(403, "Admin access required.")
    run = sync_releases(triggered_by="manual", source_slug=source_slug)
    return ReleaseSyncRunOut(
        id=run.id,
        triggered_by=run.triggered_by,
        sources_total=run.sources_total,
        sources_succeeded=run.sources_succeeded,
        sources_failed=run.sources_failed,
        items_created=run.items_created,
        items_updated=run.items_updated,
        started_at=run.started_at,
        finished_at=run.finished_at,
    )
