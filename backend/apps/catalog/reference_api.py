from __future__ import annotations

import logging
import math
from typing import Any

from ninja import Query, Router, Schema
from ninja.errors import HttpError
from pydantic import Field

from apps.accounts.auth import WorkspaceAuth, enforce_rate_limit
from apps.catalog.models import ReferenceSyncLog, StaticMarketBaseline
from apps.catalog.reference_catalog import match_static_reference, resolve_canonical_issue
from apps.catalog.reference_data.banknote_guru import analyze_us_serial
from apps.catalog.reference_data.grading import (
    DESIGNATION_ELIGIBILITY,
    filter_photograde_plates,
    get_eligible_designations_for_series,
    lookup_glossary_term,
)
from apps.catalog.reference_data.storage_fit import recommend_storage_fit
from apps.catalog.reference_sync import get_reference_coverage_status
from apps.valuation.services import compute_grading_roi_usd

logger = logging.getLogger(__name__)

reference_router = Router(tags=["Reference Data"], auth=WorkspaceAuth())


class SerialAnalysisIn(Schema):
    serial_number: str = Field(..., max_length=64)


def _rl(request: Any, scope: str) -> None:
    enforce_rate_limit(request, scope, identifier=str(request.user.id), limit=120, window_seconds=60)


@reference_router.get("/lookup")
def reference_lookup(
    request: Any,
    q: str = Query("", max_length=200),
    category: str | None = Query(None, max_length=32),
    year: str | None = Query(None, max_length=16),
) -> dict[str, Any]:
    """Look up collectible reference specs and guru diagnostics locally."""
    _rl(request, "reference_lookup")
    hints: dict[str, Any] = {}
    if category:
        hints["category"] = category
    if year:
        hints["year"] = year
    res = match_static_reference(q, hints)
    if res:
        canon = resolve_canonical_issue(str(res.get("key") or ""))
        if canon is not None:
            res["canonical_issue_id"] = canon["canonical_issue_id"]
            res["canonical_type_id"] = canon["canonical_type_id"]
            res["provenance"] = canon["provenance"]
            res["estimates"] = canon["estimates"]
        return res
    return {"matched": False, "query": q}


@reference_router.get("/issues/{identifier}")
def reference_canonical_issue(request: Any, identifier: str) -> dict[str, Any]:
    """Return canonical issue/type details by canonical ULID or legacy ref_key alias."""
    _rl(request, "reference_lookup")
    resolved = resolve_canonical_issue(identifier)
    if resolved is None:
        raise HttpError(404, f"Canonical corpus record not found: {identifier}")
    return resolved


@reference_router.post("/analyze-serial")
def reference_analyze_serial(request: Any, payload: SerialAnalysisIn) -> dict[str, Any]:
    """Deterministic fancy serial number pattern and FRB district analysis."""
    _rl(request, "reference_serial")
    return analyze_us_serial(payload.serial_number)


@reference_router.get("/storage-fit")
def reference_storage_fit(
    request: Any,
    item_type: str = Query("COIN", max_length=32),
    diameter_mm: float | None = None,
    thickness_mm: float | None = None,
    point_thickness: int | None = None,
) -> dict[str, Any]:
    """Recommend capsule, tube, toploader, or sleeve protection sizing."""
    _rl(request, "reference_storage_fit")
    return recommend_storage_fit(
        item_type=item_type,
        diameter_mm=diameter_mm,
        thickness_mm=thickness_mm,
        point_thickness=point_thickness,
    )


@reference_router.get("/grading-roi")
def reference_grading_roi(
    request: Any,
    raw_value: float,
    graded_value: float,
    service: str = Query("PCGS", max_length=24),
    tier: str = Query("ECONOMY", max_length=24),
) -> dict[str, Any]:
    """Compute deterministic grading ROI backed by StaticGradingReference fee schedule."""
    _rl(request, "reference_grading_roi")
    if (
        not math.isfinite(raw_value)
        or not math.isfinite(graded_value)
        or raw_value < 0
        or graded_value < 0
    ):
        raise HttpError(400, "raw_value and graded_value must be finite non-negative numbers.")
    upside = compute_grading_roi_usd(
        raw_market_val=raw_value,
        graded_market_val=graded_value,
        service=service,
        tier=tier,
    )
    return {
        "raw_value": str(raw_value),
        "graded_value": str(graded_value),
        "service": service.upper(),
        "tier": tier.upper(),
        "grading_upside_usd": str(upside),
    }


@reference_router.get("/grading/designations")
def reference_grading_designations(
    request: Any,
    series: str = Query("", max_length=120),
    grade: str = Query("", max_length=32),
    category: str = Query("COIN", max_length=24),
    title: str = Query("", max_length=200),
) -> dict[str, Any]:
    """Return canonical designation eligibility matrix and optional series-filtered list."""
    _rl(request, "reference_grading_designations")
    eligible = get_eligible_designations_for_series(
        series=series,
        category=category,
        grade=grade,
        title=title,
    )
    return {
        "eligibility": DESIGNATION_ELIGIBILITY,
        "eligible_for_item": eligible,
    }


@reference_router.get("/grading/photograde")
def reference_grading_photograde(
    request: Any,
    series: str = Query("", max_length=120),
) -> dict[str, Any]:
    """Return clean-room Photograde wear-progression manifest and optional CC0 slots."""
    _rl(request, "reference_grading_photograde")
    return filter_photograde_plates(series=series)


@reference_router.get("/glossary")
def reference_glossary(request: Any, term: str = Query("", max_length=120)) -> dict[str, Any]:
    """Look up collector and grading terminology definitions."""
    _rl(request, "reference_glossary")
    defn = lookup_glossary_term(term)
    if defn:
        fn = defn.get("full_name") or ""
        ds = defn.get("desc") or ""
        desc = f"{fn}: {ds}" if fn and ds else (fn or ds)
    else:
        desc = None
    return {"term": term, "definition": desc, "details": defn}


@reference_router.get("/market-baselines")
def reference_market_baselines(
    request: Any,
    kind: str | None = Query(None, max_length=32),
    symbol: str | None = Query(None, max_length=16),
) -> list[dict[str, Any]]:
    """Return latest market baseline metrics (FX rates, spot snapshots, GSR)."""
    _rl(request, "reference_baselines")
    qs = StaticMarketBaseline.objects.all()
    if kind:
        qs = qs.filter(metric_kind=kind.upper())
    if symbol:
        qs = qs.filter(symbol=symbol.upper())
    return [
        {
            "ref_key": b.ref_key,
            "metric_kind": b.metric_kind,
            "symbol": b.symbol,
            "as_of_date": b.as_of_date.isoformat() if b.as_of_date else None,
            "value": str(b.value),
            "source_name": b.source_name,
            "extra_metrics": b.extra_metrics,
        }
        for b in qs[:100]
    ]


@reference_router.get("/sync-status")
def reference_sync_status(request: Any) -> list[dict[str, Any]]:
    """Return recent sync execution logs."""
    _rl(request, "reference_sync_status")
    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    logs = ReferenceSyncLog.objects.order_by("-started_at")[:20]
    return [
        {
            "id": log.id,
            "sync_tier": log.sync_tier,
            "source_name": log.source_name,
            "status": log.status,
            "records_upserted": log.records_upserted,
            "error_message": (
                log.error_message
                if is_admin
                else ("Sync completed with warnings." if log.error_message else "")
            ),
            "started_at": log.started_at.isoformat() if log.started_at else None,
            "completed_at": log.completed_at.isoformat() if log.completed_at else None,
        }
        for log in logs
    ]


@reference_router.get("/coverage")
def reference_coverage(request: Any) -> dict[str, Any]:
    """Return per-domain factual corpus coverage counts and completeness gates."""
    _rl(request, "reference_coverage")
    return get_reference_coverage_status()


@reference_router.get("/pricing/lookup")
def reference_pricing_lookup(
    request: Any,
    q: str = Query("", max_length=200),
    asset_class: str = Query("COIN", max_length=16),
    year: str = Query("", max_length=16),
    mint_mark: str = Query("", max_length=8),
    grade: str = Query("", max_length=24),
    grading_service: str = Query("NONE", max_length=20),
    metal_type: str = Query("NONE", max_length=16),
    fine_troy_oz: float = Query(0.0, ge=0.0, le=10000.0),
) -> dict[str, Any]:
    """Resolve deterministic local pricing for an item descriptor without exposing tenant data."""
    from decimal import Decimal
    from types import SimpleNamespace

    from apps.valuation.local_pricing import build_canonical_pricing_keys, lookup_local_price
    from apps.valuation.services import get_latest_spot_map

    _rl(request, "reference_pricing_lookup")
    if not math.isfinite(fine_troy_oz):
        raise HttpError(400, "fine_troy_oz must be finite.")
    probe = SimpleNamespace(
        category=asset_class.upper() if asset_class.upper() in {"COIN", "PAPER", "BAR", "ROUND", "CARD", "SLAB"} else "COIN",
        is_card_item=asset_class.upper() == "CARD",
        title=q.strip(),
        series="",
        denomination="",
        notes="",
        country="",
        year=year.strip(),
        mint_mark=mint_mark.strip().upper(),
        metal_type=metal_type.strip().upper() or "NONE",
        fine_troy_oz=Decimal(str(fine_troy_oz)),
        weight_value=Decimal(str(fine_troy_oz)),
        weight_unit="OZ_T",
        melt_value_unit=Decimal("0.00"),
        grading_service=grading_service.strip().upper() or "NONE",
        grade=grade.strip(),
        estimated_grade=grade.strip(),
        attributes={},
        variety="",
        error_type="",
        is_key_date=False,
    )
    keys = build_canonical_pricing_keys(probe)
    spots = get_latest_spot_map()
    hit = lookup_local_price(probe, spots)
    if not hit:
        return {"matched": False, "canonical_key": keys["primary_key"], "grade_bucket": keys["grade_bucket"]}
    return {
        "matched": True,
        "canonical_key": hit["canonical_key"],
        "entry_source": hit["entry_source"],
        "grading_tier": hit["grading_tier"],
        "grade_bucket": hit["grade_bucket"],
        "pricing_basis": hit["pricing_basis"],
        "low_usd": hit["low_usd"],
        "mid_usd": hit["mid_usd"],
        "high_usd": hit["high_usd"],
        "as_of_date": hit["as_of_date"],
        "sample_count": hit["sample_count"],
        "is_live_synced": hit["is_live_synced"],
    }


@reference_router.get("/pricing/status")
def reference_pricing_status(request: Any) -> dict[str, Any]:
    """Return active LocalPriceEntry counts by asset class/source and recent pricing sync logs."""
    from django.db.models import Count, Max

    from apps.valuation.models import LocalPriceEntry

    _rl(request, "reference_pricing_status")
    is_admin = bool(getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False))
    by_class = list(
        LocalPriceEntry.objects.filter(is_active=True)
        .values("asset_class")
        .annotate(count=Count("id"), latest_as_of=Max("as_of_date"))
        .order_by("asset_class")
    )
    by_source = list(
        LocalPriceEntry.objects.filter(is_active=True)
        .values("source_name")
        .annotate(count=Count("id"), latest_as_of=Max("as_of_date"))
        .order_by("source_name")
    )
    logs = ReferenceSyncLog.objects.filter(sync_tier=ReferenceSyncLog.SyncTier.PRICING).order_by("-started_at")[:15]
    return {
        "total_active_entries": LocalPriceEntry.objects.filter(is_active=True).count(),
        "by_asset_class": [
            {
                "asset_class": r["asset_class"],
                "count": r["count"],
                "latest_as_of": r["latest_as_of"].isoformat() if r["latest_as_of"] else None,
            }
            for r in by_class
        ],
        "by_source": [
            {
                "source_name": r["source_name"],
                "count": r["count"],
                "latest_as_of": r["latest_as_of"].isoformat() if r["latest_as_of"] else None,
            }
            for r in by_source
        ],
        "recent_logs": [
            {
                "source_name": log.source_name,
                "status": log.status,
                "records_upserted": log.records_upserted,
                "error_message": (
                    log.error_message
                    if is_admin
                    else ("Sync completed with warnings." if log.error_message else "")
                ),
                "started_at": log.started_at.isoformat() if log.started_at else None,
                "completed_at": log.completed_at.isoformat() if log.completed_at else None,
            }
            for log in logs
        ],
    }


def _load_compiled_manifest() -> dict[str, Any]:
    import json
    from pathlib import Path

    manifest_path = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled" / "manifest.json"
    if not manifest_path.exists():
        raise HttpError(404, "Compiled offline reference bundle not found.")
    return json.loads(manifest_path.read_text(encoding="utf-8"))


@reference_router.get("/verification-profiles")
def reference_verification_profiles(request: Any) -> dict[str, Any]:
    """Return canonical acoustic ping profiles and physical authenticity tolerances."""
    import json
    from pathlib import Path

    _rl(request, "reference_verification_profiles")
    profiles_path = (
        Path(__file__).resolve().parent / "reference_data" / "acoustic_ping_profiles.json"
    )
    if not profiles_path.exists():
        raise HttpError(404, "Canonical verification profiles file not found.")
    return json.loads(profiles_path.read_text(encoding="utf-8"))


@reference_router.get("/offline-manifest")
def reference_offline_manifest(request: Any) -> dict[str, Any]:
    """Return the versioned offline corpus manifest with per-chunk SHA-256 hashes."""
    _rl(request, "reference_offline_manifest")
    return _load_compiled_manifest()


@reference_router.get("/offline-chunk/{chunk_name}")
def reference_offline_chunk(request: Any, chunk_name: str) -> list[dict[str, Any]]:
    """Return a single normalized offline corpus chunk validated strictly against manifest keys."""
    import json
    from pathlib import Path

    _rl(request, "reference_offline_chunk")
    manifest = _load_compiled_manifest()
    chunks = manifest.get("chunks") or {}
    meta = chunks.get(chunk_name)
    if meta is None:
        raise HttpError(404, f"Unknown offline reference chunk: {chunk_name}")
    compiled_dir = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled"
    chunk_path = (compiled_dir / meta["file"]).resolve()
    if not str(chunk_path).startswith(str(compiled_dir.resolve())) or not chunk_path.exists():
        raise HttpError(404, f"Offline reference chunk file missing: {chunk_name}")
    return json.loads(chunk_path.read_text(encoding="utf-8"))


@reference_router.get("/tcg-packs/manifest")
def reference_tcg_packs_manifest(request: Any) -> dict[str, Any]:
    """Return manifest of opt-in, facts-only downloadable TCG franchise packs."""
    import json
    from pathlib import Path

    _rl(request, "reference_tcg_packs_manifest")
    manifest_path = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled" / "tcg_packs" / "manifest.json"
    if not manifest_path.exists():
        return {"schema_version": 1, "packs": {}}
    return json.loads(manifest_path.read_text(encoding="utf-8"))


@reference_router.get("/tcg-packs/{pack_id}")
def reference_tcg_pack_download(request: Any, pack_id: str) -> dict[str, Any]:
    """Serve a single opt-in TCG franchise pack validated against manifest keys."""
    import json
    from pathlib import Path

    _rl(request, "reference_tcg_pack_download")
    packs_dir = Path(__file__).resolve().parent / "fixtures" / "reference" / "compiled" / "tcg_packs"
    manifest_path = packs_dir / "manifest.json"
    if not manifest_path.exists():
        raise HttpError(404, "TCG packs manifest not found.")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    meta = (manifest.get("packs") or {}).get(pack_id)
    if meta is None:
        raise HttpError(404, f"Unknown TCG franchise pack: {pack_id}")
    pack_path = (packs_dir / meta["file"]).resolve()
    if not str(pack_path).startswith(str(packs_dir.resolve())) or not pack_path.exists():
        raise HttpError(404, f"TCG pack file missing: {pack_id}")
    return json.loads(pack_path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Knowledge Base Browser & Stewardship Endpoints (kb-foundation-6)
# ---------------------------------------------------------------------------
def _require_operator(request: Any) -> None:
    user = getattr(request, "user", None)
    if not (getattr(user, "is_staff", False) or getattr(user, "is_superuser", False)):
        raise HttpError(403, "Operator access required.")


@reference_router.get("/knowledge/search")
def knowledge_search(
    request: Any,
    q: str = "",
    category: str = "",
    issuer: str = "",
    year: int | None = None,
    metal: str = "",
    page: int = 1,
    page_size: int = 20,
) -> dict[str, Any]:
    _rl(request, "knowledge_search")
    from .knowledge_service import search_knowledge

    return search_knowledge(
        q=q, category=category, issuer=issuer, year=year, metal=metal, page=page, page_size=page_size
    )


@reference_router.get("/knowledge/browse")
def knowledge_browse(
    request: Any,
    category: str = "",
    issuer_id: str = "",
    type_id: str = "",
) -> dict[str, Any]:
    _rl(request, "knowledge_browse")
    from .knowledge_service import browse_knowledge

    return browse_knowledge(category=category, issuer_id=issuer_id, type_id=type_id)


@reference_router.get("/knowledge/issues/{issue_id}")
def knowledge_issue_detail(request: Any, issue_id: str) -> dict[str, Any]:
    _rl(request, "knowledge_issue_detail")
    from .knowledge_service import get_issue_detail

    detail = get_issue_detail(issue_id, workspace=request.workspace)
    if detail is None:
        raise HttpError(404, "Issue not found.")
    return detail


@reference_router.get("/knowledge/glossary")
def knowledge_glossary(request: Any, q: str = "", domain: str = "") -> dict[str, Any]:
    _rl(request, "knowledge_glossary")
    from .knowledge_service import load_glossary

    return {"items": load_glossary(query=q, domain=domain)}


@reference_router.get("/knowledge/care-guides")
def knowledge_care_guides(request: Any, category: str = "", metal: str = "") -> dict[str, Any]:
    _rl(request, "knowledge_care_guides")
    from .knowledge_service import load_care_guides

    return {"items": load_care_guides(category=category, metal=metal)}


class _StewardshipReportIn(Schema):
    record_id: str
    description: str
    record_type: str = "ISSUE"
    field_name: str = ""
    source_url: str = ""


class _StewardshipReviewIn(Schema):
    decision: str
    note: str = ""


class _StewardshipSuppressionIn(Schema):
    record_id: str
    reason: str
    record_type: str = "ISSUE"
    field_name: str = ""


@reference_router.post("/stewardship/reports")
def stewardship_submit_report(request: Any, payload: _StewardshipReportIn) -> dict[str, Any]:
    _rl(request, "stewardship_submit_report")
    from .knowledge_service import submit_correction_report

    record_id = payload.record_id.strip()
    description = payload.description.strip()
    if not record_id or not description:
        raise HttpError(400, "record_id and description are required.")
    try:
        report = submit_correction_report(
            reporter=request.user,
            record_id=record_id,
            description=description,
            record_type=payload.record_type,
            field_name=payload.field_name,
            source_url=payload.source_url,
        )
    except ValueError as exc:
        raise HttpError(429, str(exc)) from exc
    return {"id": str(report.id), "status": report.status, "record_id": report.record_id}


@reference_router.get("/stewardship/reports")
def stewardship_list_reports(request: Any) -> dict[str, Any]:
    _rl(request, "stewardship_list_reports")
    from .stewardship_models import CorpusCorrectionReport

    qs = CorpusCorrectionReport.objects.all()
    if not (getattr(request.user, "is_staff", False) or getattr(request.user, "is_superuser", False)):
        qs = qs.filter(reporter=request.user)
    return {
        "items": [
            {
                "id": str(r.id),
                "record_type": r.record_type,
                "record_id": r.record_id,
                "field_name": r.field_name,
                "description": r.description,
                "status": r.status,
                "reviewer_note": r.reviewer_note,
            }
            for r in qs[:100]
        ]
    }


@reference_router.post("/stewardship/reports/{report_id}/review")
def stewardship_review_report(request: Any, report_id: str, payload: _StewardshipReviewIn) -> dict[str, Any]:
    _require_operator(request)
    from .knowledge_service import review_correction_report
    from .stewardship_models import CorpusCorrectionReport

    report = CorpusCorrectionReport.objects.filter(id=report_id).first()
    if report is None:
        raise HttpError(404, "Report not found.")
    try:
        review_correction_report(
            report,
            reviewer=request.user,
            decision=payload.decision,
            note=payload.note,
        )
    except ValueError as exc:
        raise HttpError(400, str(exc)) from exc
    return {"id": str(report.id), "status": report.status}


@reference_router.get("/stewardship/proposals/export")
def stewardship_export_proposals(request: Any) -> dict[str, Any]:
    _require_operator(request)
    from .knowledge_service import export_approved_proposals

    return {"items": export_approved_proposals()}


@reference_router.post("/stewardship/suppressions")
def stewardship_create_suppression(request: Any, payload: _StewardshipSuppressionIn) -> dict[str, Any]:
    _require_operator(request)
    from .stewardship_models import CorpusSuppression

    record_id = payload.record_id.strip()
    reason = payload.reason.strip()
    if not record_id or not reason:
        raise HttpError(400, "record_id and reason are required.")
    sup = CorpusSuppression.objects.create(
        record_type=payload.record_type.upper()[:40],
        record_id=record_id[:128],
        field_name=payload.field_name[:80],
        reason=reason,
        suppressed_by=request.user,
        active=True,
    )
    return {"id": str(sup.id), "record_id": sup.record_id, "field_name": sup.field_name, "active": sup.active}


@reference_router.get("/stewardship/feeds/overdue")
def stewardship_overdue_feeds(request: Any) -> dict[str, Any]:
    _require_operator(request)
    from .knowledge_service import list_overdue_feeds

    return {"items": list_overdue_feeds()}
