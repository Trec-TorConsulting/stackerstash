"""Privacy-safe identification & appraisal fallback telemetry and backlog reporting."""

from __future__ import annotations

from collections import Counter
from datetime import date, timedelta
from typing import Any

from django.utils import timezone

from apps.vision.models import IdentificationFallbackDailyRollup, IdentificationFallbackEvent

_FORBIDDEN_KEYS = frozenset(
    {
        "image",
        "images",
        "photo",
        "user",
        "user_id",
        "workspace",
        "workspace_id",
        "serial_number",
        "cert_number",
        "assay_serial",
    }
)


def record_fallback_event(
    *,
    resolving_stage: str,
    escalation_reasons: list[str] | None = None,
    category: str = "",
    resolved_issue_id: str = "",
    best_candidate_type: str = "",
    missing_fields: list[str] | None = None,
    corpus_grounded: bool = False,
    **extra_ignored: Any,
) -> IdentificationFallbackEvent:
    """Persist a tenant-free telemetry event; any forbidden fields are silently dropped."""
    # Explicitly ignore forbidden identifiers even if passed accidentally.
    for key in list(extra_ignored):
        if key in _FORBIDDEN_KEYS:
            extra_ignored.pop(key, None)

    reasons = [str(r).strip()[:64] for r in (escalation_reasons or []) if str(r).strip()]
    missing = [str(m).strip()[:64] for m in (missing_fields or []) if str(m).strip()]
    return IdentificationFallbackEvent.objects.create(
        resolving_stage=str(resolving_stage or "UNKNOWN")[:32],
        escalation_reasons=reasons[:20],
        category=str(category or "")[:24],
        resolved_issue_id=str(resolved_issue_id or "")[:128],
        best_candidate_type=str(best_candidate_type or "")[:128],
        missing_fields=missing[:20],
        corpus_grounded=bool(corpus_grounded),
    )


def purge_expired_fallback_events(retention_days: int = 180) -> int:
    """Delete telemetry events older than retention_days."""
    cutoff = timezone.now() - timedelta(days=max(1, int(retention_days)))
    deleted, _ = IdentificationFallbackEvent.objects.filter(created_at__lt=cutoff).delete()
    return deleted


def rollup_fallback_events(target_date: date | None = None) -> int:
    """Aggregate fallback events for a UTC day into IdentificationFallbackDailyRollup."""
    day = target_date or timezone.now().date()
    qs = IdentificationFallbackEvent.objects.filter(created_at__date=day)
    counts: Counter[tuple[str, str, str, str]] = Counter()
    for ev in qs.iterator():
        reasons = ev.escalation_reasons or ["NONE"]
        fields = ev.missing_fields or ["NONE"]
        for reason in reasons:
            for mf in fields:
                counts[(ev.category, ev.resolving_stage, str(reason), str(mf))] += 1

    upserted = 0
    for (cat, stage, reason, mf), cnt in counts.items():
        IdentificationFallbackDailyRollup.objects.update_or_create(
            day=day,
            category=cat,
            resolving_stage=stage,
            reason=reason,
            missing_field=mf,
            defaults={"event_count": cnt},
        )
        upserted += 1
    return upserted


def build_fallback_backlog_report(days: int = 7) -> dict[str, Any]:
    """Return fallback events ranked by reason, category, type, and missing field."""
    window = max(1, min(365, int(days)))
    since = timezone.now() - timedelta(days=window)
    events = list(IdentificationFallbackEvent.objects.filter(created_at__gte=since))

    by_reason: Counter[str] = Counter()
    by_category: Counter[str] = Counter()
    by_type: Counter[str] = Counter()
    by_missing: Counter[str] = Counter()

    for ev in events:
        if ev.category:
            by_category[ev.category] += 1
        if ev.best_candidate_type:
            by_type[ev.best_candidate_type] += 1
        for r in ev.escalation_reasons or []:
            by_reason[str(r)] += 1
        for m in ev.missing_fields or []:
            by_missing[str(m)] += 1

    def _ranked(counter: Counter[str], key_name: str) -> list[dict[str, Any]]:
        return [{key_name: k, "count": v} for k, v in counter.most_common()]

    return {
        "window_days": window,
        "total_events": len(events),
        "by_reason": _ranked(by_reason, "reason"),
        "by_category": _ranked(by_category, "category"),
        "by_type": _ranked(by_type, "type"),
        "by_missing_field": _ranked(by_missing, "field"),
    }
