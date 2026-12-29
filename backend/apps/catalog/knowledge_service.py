"""Knowledge browser search/detail, glossary, care guides, and corpus stewardship services."""

from __future__ import annotations

import json
from datetime import timedelta
from pathlib import Path
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import (
    CorpusEstimate,
    CorpusIssue,
    CorpusIssuer,
    CorpusSpec,
    CorpusType,
)
from apps.catalog.stewardship_models import (
    CorpusChangeProposal,
    CorpusCorrectionReport,
    CorpusIntakeFeed,
    CorpusSuppression,
)

_DATA_CORPUS_DIR = Path(__file__).resolve().parents[3] / "data" / "corpus"
_FORBIDDEN_PROPOSAL_KEYS = frozenset(
    {"workspace", "workspace_id", "user", "user_id", "item_id", "photo", "photos", "price", "prices", "holdings"}
)


def load_glossary(*, query: str = "", domain: str = "") -> list[dict[str, Any]]:
    path = _DATA_CORPUS_DIR / "glossary.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    q = (query or "").strip().lower()
    dom = (domain or "").strip().upper()
    out: list[dict[str, Any]] = []
    for row in rows:
        if dom and str(row.get("domain") or "").upper() != dom:
            continue
        if q:
            hay = f"{row.get('term', '')} {row.get('expansion', '')} {row.get('definition', '')}".lower()
            if q not in hay:
                continue
        out.append(row)
    return out


def load_care_guides(*, category: str = "", metal: str = "") -> list[dict[str, Any]]:
    path = _DATA_CORPUS_DIR / "care_guides.json"
    rows = json.loads(path.read_text(encoding="utf-8")) if path.exists() else []
    cat = (category or "").strip().upper()
    met = (metal or "").strip().upper()
    out: list[dict[str, Any]] = []
    for row in rows:
        cats = [str(c).upper() for c in (row.get("categories") or [])]
        mets = [str(m).upper() for m in (row.get("metals") or [])]
        if cat and cat not in cats:
            continue
        if met and met not in mets:
            continue
        out.append(row)
    return out


def get_suppressed_fields(record_type: str, record_id: str) -> tuple[bool, set[str]]:
    """Return ``(whole_record_suppressed, suppressed_field_names)``."""
    rows = list(
        CorpusSuppression.objects.filter(
            record_type=record_type.upper(),
            record_id=record_id,
            active=True,
        ).values_list("field_name", flat=True)
    )
    whole = any(not f for f in rows)
    fields = {f for f in rows if f}
    return whole, fields


def search_knowledge(
    *,
    q: str = "",
    category: str = "",
    issuer: str = "",
    year: int | None = None,
    metal: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    """Paginated search across published issues, glossary terms, and care guides."""
    pg = max(1, int(page))
    ps = max(1, min(100, int(page_size)))
    qs = CorpusIssue.objects.select_related("corpus_type", "issuer", "spec").filter(review_status="REVIEWED")
    if q.strip():
        qs = qs.filter(Q(title__icontains=q.strip()) | Q(issue_id__icontains=q.strip()) | Q(denomination__icontains=q.strip()))
    if category.strip():
        qs = qs.filter(asset_class__iexact=category.strip())
    if issuer.strip():
        qs = qs.filter(Q(issuer__name__icontains=issuer.strip()) | Q(issuer__issuer_id__iexact=issuer.strip()))
    if year is not None:
        qs = qs.filter(year=int(year))
    if metal.strip():
        qs = qs.filter(spec__metal_type__iexact=metal.strip())

    suppressed_whole = set(
        CorpusSuppression.objects.filter(record_type="ISSUE", field_name="", active=True).values_list(
            "record_id", flat=True
        )
    )
    if suppressed_whole:
        qs = qs.exclude(issue_id__in=suppressed_whole)

    total = qs.count()
    start = (pg - 1) * ps
    items = [
        {
            "issue_id": iss.issue_id,
            "title": iss.title,
            "asset_class": iss.asset_class,
            "issuer": iss.issuer.name if iss.issuer else "",
            "year": iss.year,
            "denomination": iss.denomination,
        }
        for iss in qs[start : start + ps]
    ]
    return {
        "page": pg,
        "page_size": ps,
        "total": total,
        "issues": items,
        "glossary": load_glossary(query=q)[:10] if q.strip() else [],
        "care_guides": load_care_guides(category=category, metal=metal),
    }


def browse_knowledge(
    *,
    category: str = "",
    issuer_id: str = "",
    type_id: str = "",
) -> dict[str, Any]:
    if type_id:
        issues = list(
            CorpusIssue.objects.filter(corpus_type_id=type_id, review_status="REVIEWED").values(
                "issue_id", "title", "year", "mint_mark", "denomination"
            )[:200]
        )
        return {"level": "issues", "items": issues}
    if issuer_id:
        types = list(
            CorpusType.objects.filter(issuer_id=issuer_id, review_status="REVIEWED").values(
                "type_id", "name", "asset_class", "denomination", "year_start", "year_end"
            )[:200]
        )
        return {"level": "types", "items": types}
    if category:
        issuers = list(
            CorpusIssuer.objects.filter(types__asset_class__iexact=category, review_status="REVIEWED")
            .distinct()
            .values("issuer_id", "name", "iso_code")[:200]
        )
        return {"level": "issuers", "items": issuers}
    categories = list(
        CorpusType.objects.filter(review_status="REVIEWED")
        .values_list("asset_class", flat=True)
        .distinct()
        .order_by("asset_class")
    )
    return {"level": "categories", "items": [{"category": c} for c in categories]}


def get_issue_detail(issue_id: str, *, workspace) -> dict[str, Any] | None:
    """Return issue facts, estimates, guides, source metadata, and tenant-scoped vault count."""
    whole, suppressed_fields = get_suppressed_fields("ISSUE", issue_id)
    if whole:
        return None
    issue = (
        CorpusIssue.objects.select_related("corpus_type", "issuer", "source", "spec")
        .filter(issue_id=issue_id, review_status="REVIEWED")
        .first()
    )
    if issue is None:
        return None

    facts: dict[str, Any] = {
        "title": issue.title,
        "asset_class": issue.asset_class,
        "issuer": issue.issuer.name if issue.issuer else "",
        "year": issue.year,
        "mint_mark": issue.mint_mark,
        "denomination": issue.denomination,
        "mintage": issue.mintage,
    }
    spec: CorpusSpec | None = issue.spec
    metal = ""
    if spec is not None:
        metal = spec.metal_type or ""
        if spec.composition:
            facts["composition"] = spec.composition
        if spec.weight_g is not None:
            facts["weight_g"] = float(spec.weight_g)
        if spec.diameter_mm is not None:
            facts["diameter_mm"] = float(spec.diameter_mm)
        if spec.thickness_mm is not None:
            facts["thickness_mm"] = float(spec.thickness_mm)
        if spec.edge_type:
            facts["edge_type"] = spec.edge_type
    for fname in suppressed_fields:
        facts.pop(fname, None)

    estimates = [
        {
            "estimate_kind": e.estimate_kind,
            "value": e.value,
            "estimator": e.estimator,
            "is_estimate": True,
        }
        for e in CorpusEstimate.objects.filter(issue_id=issue.issue_id, review_status="REVIEWED")
    ]
    vault_holding_count = CollectionItem.objects.filter(
        workspace=workspace, canonical_issue_id=issue.issue_id
    ).count()
    return {
        "issue_id": issue.issue_id,
        "type_id": issue.corpus_type_id,
        "facts": facts,
        "estimates": estimates,
        "care_guides": load_care_guides(category=issue.asset_class, metal=metal),
        "source": {
            "source_id": issue.source.source_id,
            "publisher": issue.source.publisher,
            "title": issue.source.title,
            "review_date": issue.review_date.isoformat() if issue.review_date else None,
        },
        "vault_holding_count": vault_holding_count,
    }


def sanitize_proposal_payload(payload: dict[str, Any]) -> dict[str, Any]:
    """Strip any forbidden vault/user/photo/price keys from a proposal payload."""
    return {k: v for k, v in (payload or {}).items() if k not in _FORBIDDEN_PROPOSAL_KEYS}


def submit_correction_report(
    *,
    reporter,
    record_id: str,
    description: str,
    record_type: str = "ISSUE",
    field_name: str = "",
    source_url: str = "",
    daily_limit: int = 20,
) -> CorpusCorrectionReport:
    since = timezone.now() - timedelta(days=1)
    recent_count = CorpusCorrectionReport.objects.filter(reporter=reporter, created_at__gte=since).count()
    if recent_count >= daily_limit:
        raise ValueError("Daily correction report limit exceeded.")
    return CorpusCorrectionReport.objects.create(
        reporter=reporter,
        record_type=record_type.upper()[:40],
        record_id=record_id[:128],
        field_name=field_name[:80],
        description=description.strip(),
        source_url=source_url.strip()[:500],
        status=CorpusCorrectionReport.Status.OPEN,
    )


def review_correction_report(
    report: CorpusCorrectionReport,
    *,
    reviewer,
    decision: str,
    note: str = "",
) -> CorpusCorrectionReport:
    status_val = decision.strip().upper()
    if status_val not in {
        CorpusCorrectionReport.Status.ACCEPTED,
        CorpusCorrectionReport.Status.REJECTED,
        CorpusCorrectionReport.Status.MERGED,
    }:
        raise ValueError(f"Invalid decision: {decision}")
    report.status = status_val
    report.reviewer = reviewer
    report.reviewer_note = note.strip()
    report.reviewed_at = timezone.now()
    report.save(update_fields=["status", "reviewer", "reviewer_note", "reviewed_at"])
    if status_val == CorpusCorrectionReport.Status.ACCEPTED:
        CorpusChangeProposal.objects.create(
            proposal_kind=CorpusChangeProposal.Kind.CORRECTION,
            source_ref=report.record_id,
            payload_json={
                "record_type": report.record_type,
                "record_id": report.record_id,
                "field_name": report.field_name,
                "description": report.description,
                "source_url": report.source_url,
                "reviewer": getattr(reviewer, "email", str(reviewer)),
            },
            status=CorpusChangeProposal.Status.APPROVED,
            reviewer=reviewer,
            reviewer_note=note.strip(),
            reviewed_at=report.reviewed_at,
        )
    return report


def export_approved_proposals() -> list[dict[str, Any]]:
    return [
        {
            "id": str(p.id),
            "proposal_kind": p.proposal_kind,
            "source_ref": p.source_ref,
            "payload": p.payload_json,
            "reviewer_note": p.reviewer_note,
            "reviewed_at": p.reviewed_at.isoformat() if p.reviewed_at else None,
        }
        for p in CorpusChangeProposal.objects.filter(status=CorpusChangeProposal.Status.APPROVED)
    ]


def run_intake_feed(feed: CorpusIntakeFeed, records: list[dict[str, Any]] | None = None, *, error: str = "") -> dict[str, Any]:
    """Poll/process an intake feed without mutating published corpus records."""
    now = timezone.now()
    feed.last_polled_at = now
    if error:
        feed.last_error = error[:500]
        feed.save(update_fields=["last_polled_at", "last_error"])
        return {"status": "ERROR", "proposed": 0, "error": feed.last_error}
    proposed = 0
    for rec in records or []:
        if isinstance(rec, dict):
            CorpusChangeProposal.objects.create(
                proposal_kind=CorpusChangeProposal.Kind.INTAKE_FEED,
                source_ref=str(rec.get("record_id") or feed.feed_key)[:160],
                payload_json=sanitize_proposal_payload(rec),
                status=(
                    CorpusChangeProposal.Status.APPROVED
                    if feed.auto_accept
                    else CorpusChangeProposal.Status.PENDING
                ),
            )
            proposed += 1
    feed.last_success_at = now
    feed.last_error = ""
    feed.next_review_due = now + timedelta(days=feed.cadence_days)
    feed.save(update_fields=["last_polled_at", "last_success_at", "last_error", "next_review_due"])
    return {"status": "OK", "proposed": proposed}


def list_overdue_feeds() -> list[dict[str, Any]]:
    now = timezone.now()
    qs = CorpusIntakeFeed.objects.filter(Q(next_review_due__isnull=True) | Q(next_review_due__lte=now))
    return [
        {
            "feed_key": f.feed_key,
            "name": f.name,
            "source_id": f.source_id,
            "cadence_days": f.cadence_days,
            "last_success_at": f.last_success_at.isoformat() if f.last_success_at else None,
            "last_error": f.last_error,
            "next_review_due": f.next_review_due.isoformat() if f.next_review_due else None,
        }
        for f in qs
    ]
