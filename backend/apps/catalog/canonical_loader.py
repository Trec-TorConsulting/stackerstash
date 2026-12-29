"""Idempotent loader syncing canonical corpus CSVs into Django Corpus* tables."""

from __future__ import annotations

import csv
import datetime as dt
import json
from decimal import Decimal
from pathlib import Path

from django.conf import settings
from django.db import transaction

from apps.catalog.reference_models import (
    CorpusAlias,
    CorpusEstimate,
    CorpusFieldSource,
    CorpusIssue,
    CorpusIssuer,
    CorpusMint,
    CorpusSource,
    CorpusSpec,
    CorpusType,
)


def _read_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as fh:
        return [{k: (v or "").strip() for k, v in row.items() if k is not None} for row in csv.DictReader(fh)]


def _bool(val: str) -> bool:
    return (val or "").strip().lower() in {"1", "true", "yes"}


def _int_or_none(val: str) -> int | None:
    s = (val or "").strip()
    return int(s) if s else None


def _dec_or_none(val: str) -> Decimal | None:
    s = (val or "").strip()
    return Decimal(s) if s else None


def _date_or_none(val: str) -> dt.date | None:
    s = (val or "").strip()
    return dt.date.fromisoformat(s) if s else None


def load_canonical_corpus_to_db(corpus_dir: Path | None = None) -> dict[str, int]:
    """Load reviewed canonical corpus CSVs into Corpus* models idempotently."""
    base = corpus_dir or (Path(settings.BASE_DIR).parent / "data" / "corpus")
    counts: dict[str, int] = {}

    with transaction.atomic():
        for r in _read_csv(base / "sources.csv"):
            CorpusSource.objects.update_or_create(
                source_id=r["source_id"],
                defaults={
                    "publisher": r["publisher"],
                    "title": r["title"],
                    "locator": r.get("locator", ""),
                    "license": r["license"],
                    "retrieval_date": _date_or_none(r.get("retrieval_date", "")),
                    "allow_storage": _bool(r.get("allow_storage", "true")),
                    "allow_redistribution": _bool(r.get("allow_redistribution", "true")),
                    "allow_offline": _bool(r.get("allow_offline", "true")),
                    "share_alike": _bool(r.get("share_alike", "false")),
                    "attribution_text": r.get("attribution_text", ""),
                    "registered_reviewer": r.get("registered_reviewer", ""),
                },
            )
            counts["sources"] = counts.get("sources", 0) + 1

        for r in _read_csv(base / "issuers.csv"):
            if r.get("review_status", "").upper() != "REVIEWED":
                continue
            CorpusIssuer.objects.update_or_create(
                issuer_id=r["issuer_id"],
                defaults={
                    "name": r["name"],
                    "iso_code": r.get("iso_code", ""),
                    "entity_kind": r.get("entity_kind", "SOVEREIGN"),
                    "year_start": _int_or_none(r.get("year_start", "")),
                    "year_end": _int_or_none(r.get("year_end", "")),
                    "parent_issuer_id": r.get("parent_issuer_id", ""),
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r["review_status"],
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["issuers"] = counts.get("issuers", 0) + 1

        for r in _read_csv(base / "mints.csv"):
            if r.get("review_status", "").upper() != "REVIEWED":
                continue
            CorpusMint.objects.update_or_create(
                mint_id=r["mint_id"],
                defaults={
                    "issuer_id": r["issuer_id"],
                    "name": r["name"],
                    "mint_mark": r.get("mint_mark", ""),
                    "city": r.get("city", ""),
                    "year_start": _int_or_none(r.get("year_start", "")),
                    "year_end": _int_or_none(r.get("year_end", "")),
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r["review_status"],
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["mints"] = counts.get("mints", 0) + 1

        for r in _read_csv(base / "types.csv"):
            if r.get("review_status", "").upper() != "REVIEWED":
                continue
            CorpusType.objects.update_or_create(
                type_id=r["type_id"],
                defaults={
                    "issuer_id": r["issuer_id"],
                    "asset_class": r["asset_class"],
                    "name": r["name"],
                    "denomination": r.get("denomination", ""),
                    "year_start": _int_or_none(r.get("year_start", "")),
                    "year_end": _int_or_none(r.get("year_end", "")),
                    "era": r.get("era", ""),
                    "is_aggregate": _bool(r.get("is_aggregate", "false")),
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r["review_status"],
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["types"] = counts.get("types", 0) + 1

        for r in _read_csv(base / "specs.csv"):
            if r.get("review_status", "").upper() != "REVIEWED":
                continue
            CorpusSpec.objects.update_or_create(
                spec_id=r["spec_id"],
                defaults={
                    "corpus_type_id": r["type_id"],
                    "year_start": _int_or_none(r.get("year_start", "")),
                    "year_end": _int_or_none(r.get("year_end", "")),
                    "metal_type": r.get("metal_type", ""),
                    "fineness": _dec_or_none(r.get("fineness", "")),
                    "composition": r.get("composition", ""),
                    "weight_g": _dec_or_none(r.get("weight_g", "")),
                    "weight_tolerance_g": _dec_or_none(r.get("weight_tolerance_g", "")),
                    "diameter_mm": _dec_or_none(r.get("diameter_mm", "")),
                    "thickness_mm": _dec_or_none(r.get("thickness_mm", "")),
                    "width_mm": _dec_or_none(r.get("width_mm", "")),
                    "height_mm": _dec_or_none(r.get("height_mm", "")),
                    "edge_type": r.get("edge_type", ""),
                    "size_class": r.get("size_class", ""),
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r["review_status"],
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["specs"] = counts.get("specs", 0) + 1

        for r in _read_csv(base / "issues.csv"):
            if r.get("review_status", "").upper() != "REVIEWED":
                continue
            CorpusIssue.objects.update_or_create(
                issue_id=r["issue_id"],
                defaults={
                    "corpus_type_id": r["type_id"],
                    "spec_id": r.get("spec_id") or None,
                    "issuer_id": r["issuer_id"],
                    "mint_id": r.get("mint_id") or None,
                    "asset_class": r["asset_class"],
                    "title": r["title"],
                    "year": _int_or_none(r.get("year", "")),
                    "year_start": _int_or_none(r.get("year_start", "")),
                    "year_end": _int_or_none(r.get("year_end", "")),
                    "inscribed_date": r.get("inscribed_date", ""),
                    "strike_period": r.get("strike_period", ""),
                    "is_bce": _bool(r.get("is_bce", "false")),
                    "is_undated": _bool(r.get("is_undated", "false")),
                    "mint_mark": r.get("mint_mark", ""),
                    "design": r.get("design", ""),
                    "finish": r.get("finish", ""),
                    "variant_key": r.get("variant_key", ""),
                    "language": r.get("language", ""),
                    "denomination": r.get("denomination", ""),
                    "mintage": _int_or_none(r.get("mintage", "")),
                    "is_aggregate": _bool(r.get("is_aggregate", "false")),
                    "catalog_numbers": json.loads(r.get("catalog_numbers_json") or "{}"),
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r["review_status"],
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["issues"] = counts.get("issues", 0) + 1

        for r in _read_csv(base / "estimates.csv"):
            if r.get("review_status", "").upper() != "REVIEWED":
                continue
            CorpusEstimate.objects.update_or_create(
                estimate_id=r["estimate_id"],
                defaults={
                    "issue_id": r["issue_id"],
                    "estimate_kind": r["estimate_kind"],
                    "value": int(r["value"]),
                    "estimator": r["estimator"],
                    "estimate_date": _date_or_none(r.get("estimate_date", "")),
                    "basis": r.get("basis", ""),
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r["review_status"],
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["estimates"] = counts.get("estimates", 0) + 1

        for r in _read_csv(base / "aliases.csv"):
            CorpusAlias.objects.update_or_create(
                alias_key=r["alias_key"],
                defaults={
                    "canonical_id": r["canonical_id"],
                    "entity_kind": r["entity_kind"],
                    "reason": r.get("reason", ""),
                },
            )
            counts["aliases"] = counts.get("aliases", 0) + 1

        for r in _read_csv(base / "field_sources.csv"):
            CorpusFieldSource.objects.update_or_create(
                record_id=r["record_id"],
                field_name=r["field_name"],
                defaults={
                    "source_id": r["source_id"],
                    "citation_locator": r.get("citation_locator", ""),
                    "review_status": r.get("review_status", "REVIEWED"),
                    "reviewer": r.get("reviewer", ""),
                    "review_date": _date_or_none(r.get("review_date", "")),
                },
            )
            counts["field_sources"] = counts.get("field_sources", 0) + 1

    return counts
