from __future__ import annotations

import logging
from datetime import date

from django.utils import timezone

from apps.releases.adapters import NormalizedRelease, fetch_release_payload, get_adapter
from apps.releases.models import ReleaseSource, ReleaseSyncRun, UpcomingRelease

logger = logging.getLogger(__name__)


def transition_expired_releases(*, today: date | None = None) -> int:
    """Transition upcoming releases whose release_date has passed to 'released'."""
    ref_today = today or timezone.localdate()
    return UpcomingRelease.objects.filter(
        status=UpcomingRelease.Status.UPCOMING,
        release_date__lt=ref_today,
    ).update(status=UpcomingRelease.Status.RELEASED, updated_at=timezone.now())


def _upsert_release_items(source: ReleaseSource, items: list[NormalizedRelease]) -> tuple[int, int]:
    created_count = 0
    updated_count = 0
    for item in items:
        _, created = UpcomingRelease.objects.update_or_create(
            source=source,
            external_id=item.external_id,
            defaults={
                "dedup_key": item.dedup_key,
                "producer_slug": item.producer_slug,
                "producer_name": item.producer_name,
                "title": item.title,
                "summary": item.summary,
                "category": item.category,
                "metal": item.metal,
                "tags": item.tags,
                "release_date": item.release_date,
                "release_date_label": item.release_date_label,
                "status": item.status,
                "mintage_limit": item.mintage_limit,
                "issue_price": item.issue_price,
                "source_url": item.source_url,
                "image_url": item.image_url,
                "published_at": item.published_at,
            },
        )
        if created:
            created_count += 1
        else:
            updated_count += 1
    return created_count, updated_count


def sync_releases(
    *,
    triggered_by: str = "schedule",
    source_slug: str | None = None,
    today: date | None = None,
) -> ReleaseSyncRun:
    """Fetch, parse, and upsert releases across enabled sources with per-source fault isolation."""
    ref_today = today or timezone.localdate()
    run = ReleaseSyncRun.objects.create(triggered_by=triggered_by)

    transition_expired_releases(today=ref_today)

    qs = ReleaseSource.objects.filter(is_enabled=True)
    if source_slug:
        qs = qs.filter(slug=source_slug)

    sources = list(qs)
    run.sources_total = len(sources)
    source_results: list[dict[str, object]] = []

    for source in sources:
        try:
            payload = fetch_release_payload(source.feed_url)
            adapter = get_adapter(source.adapter_key)
            items = adapter.parse(payload, source, today=ref_today)
            created_n, updated_n = _upsert_release_items(source, items)

            source.last_synced_at = timezone.now()
            source.last_status = "success"
            source.last_error = ""
            source.consecutive_failures = 0
            source.save(
                update_fields=[
                    "last_synced_at",
                    "last_status",
                    "last_error",
                    "consecutive_failures",
                    "updated_at",
                ]
            )

            run.sources_succeeded += 1
            run.items_created += created_n
            run.items_updated += updated_n
            source_results.append(
                {
                    "source": source.slug,
                    "status": "success",
                    "created": created_n,
                    "updated": updated_n,
                }
            )
        except Exception as exc:
            logger.warning("Release sync failed for source %s: %s", source.slug, exc)
            source.last_synced_at = timezone.now()
            source.last_status = "error"
            source.last_error = str(exc)[:1000]
            source.consecutive_failures += 1
            source.save(
                update_fields=[
                    "last_synced_at",
                    "last_status",
                    "last_error",
                    "consecutive_failures",
                    "updated_at",
                ]
            )

            run.sources_failed += 1
            source_results.append(
                {
                    "source": source.slug,
                    "status": "error",
                    "error": str(exc)[:300],
                }
            )

    run.finished_at = timezone.now()
    run.source_results = source_results
    run.save(
        update_fields=[
            "finished_at",
            "sources_total",
            "sources_succeeded",
            "sources_failed",
            "items_created",
            "items_updated",
            "source_results",
        ]
    )
    return run
