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


def sync_canonical_corpus_lossless(corpus_dir: Path | None = None) -> dict[str, int]:
    """Load canonical tables and project reviewed issues losslessly into Static*Spec tables.

    Executes inside a single atomic transaction so any failure leaves the previously
    served catalog intact. Maps SURVIVAL_MS65 (never SURVIVAL_MS) to survival_estimate_ms65.
    """
    from apps.catalog.reference_models import (
        StaticBanknoteSpec,
        StaticCardSpec,
        StaticNumismaticSpec,
    )

    with transaction.atomic():
        counts = load_canonical_corpus_to_db(corpus_dir)

        estimates_by_issue: dict[str, dict[str, int]] = {}
        for est in CorpusEstimate.objects.filter(review_status="REVIEWED"):
            estimates_by_issue.setdefault(est.issue_id, {})[est.estimate_kind] = int(est.value)

        aliases_by_canon: dict[str, str] = {}
        for al in CorpusAlias.objects.order_by("alias_key"):
            aliases_by_canon.setdefault(al.canonical_id, al.alias_key)

        projected = {"static_numismatic": 0, "static_banknote": 0, "static_card": 0}
        issues = CorpusIssue.objects.select_related("issuer", "spec", "source", "corpus_type").filter(
            review_status="REVIEWED"
        )
        for isu in issues:
            spec = isu.spec
            ref_key = aliases_by_canon.get(isu.issue_id) or isu.issue_id
            ests = estimates_by_issue.get(isu.issue_id, {})
            if isu.asset_class in {"COIN", "BULLION"}:
                StaticNumismaticSpec.objects.update_or_create(
                    ref_key=ref_key,
                    defaults={
                        "item_kind": "BULLION" if isu.asset_class == "BULLION" else "COIN",
                        "title": isu.title[:200],
                        "country": (isu.issuer.name if isu.issuer else "")[:100],
                        "series": (isu.corpus_type.name if isu.corpus_type else "")[:120],
                        "denomination": isu.denomination[:64],
                        "year_start": isu.year if isu.year is not None else isu.year_start,
                        "year_end": isu.year if isu.year is not None else isu.year_end,
                        "valid_mint_marks": [isu.mint_mark] if isu.mint_mark else [],
                        "metal_type": (spec.metal_type if spec else "")[:16],
                        "purity": spec.fineness if spec else None,
                        "weight_value": spec.weight_g if (spec and spec.weight_g is not None) else None,
                        "weight_unit": "G" if (spec and spec.weight_g is not None) else "OZ_T",
                        "gross_weight_grams": spec.weight_g if spec else None,
                        "diameter_mm": spec.diameter_mm if spec else None,
                        "thickness_mm": spec.thickness_mm if spec else None,
                        "edge_type": (spec.edge_type if spec else "")[:64],
                        "composition": (spec.composition if spec else "")[:120],
                        "mintage": isu.mintage,
                        "survival_estimate_total": ests.get("SURVIVAL_TOTAL"),
                        "survival_estimate_ms65": ests.get("SURVIVAL_MS65"),
                        "catalog_numbers": isu.catalog_numbers or {},
                        "source_name": isu.source_id[:64],
                    },
                )
                projected["static_numismatic"] += 1
            elif isu.asset_class == "BANKNOTE":
                StaticBanknoteSpec.objects.update_or_create(
                    ref_key=ref_key,
                    defaults={
                        "record_kind": "BANKNOTE",
                        "country": (isu.issuer.name if isu.issuer else "")[:100],
                        "title": isu.title[:200],
                        "series": (isu.corpus_type.name if isu.corpus_type else "")[:64],
                        "denomination": isu.denomination[:64],
                        "size_class": (spec.size_class if spec else "")[:16],
                        "width_mm": spec.width_mm if spec else None,
                        "height_mm": spec.height_mm if spec else None,
                        "source_name": isu.source_id[:64],
                    },
                )
                projected["static_banknote"] += 1
            elif isu.asset_class == "TRADING_CARD":
                cn = isu.catalog_numbers or {}
                StaticCardSpec.objects.update_or_create(
                    ref_key=ref_key,
                    defaults={
                        "card_game": (isu.issuer.name.removeprefix("TCG:") if isu.issuer else "")[:64],
                        "set_name": (isu.corpus_type.name if isu.corpus_type else "")[:160],
                        "set_code": str(cn.get("set_code") or "")[:32],
                        "card_number": str(cn.get("card_number") or "")[:32],
                        "card_name": (isu.design or isu.title)[:200],
                        "language": (isu.language or "English")[:32],
                        "source_name": isu.source_id[:64],
                    },
                )
                projected["static_card"] += 1

        counts.update(projected)
        return counts
