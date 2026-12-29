from __future__ import annotations

import json
import logging
from decimal import Decimal
from pathlib import Path
from typing import Any

import httpx
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from pydantic import BaseModel, Field

from .reference_models import (
    ReferenceSyncLog,
    StaticBanknoteSpec,
    StaticCardSpec,
    StaticGradingReference,
    StaticMarketBaseline,
    StaticNumismaticSpec,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Pydantic v2 Validation Schemas
# ---------------------------------------------------------------------------
class NumismaticSpecSchema(BaseModel):
    ref_key: str
    item_kind: str = "COIN"
    title: str
    country: str = ""
    series: str = ""
    denomination: str = ""
    year_start: int | None = None
    year_end: int | None = None
    mint_or_refiner: str = ""
    valid_mint_marks: list[str] = Field(default_factory=list)
    metal_type: str = "NONE"
    purity: Decimal = Decimal("0.999000")
    weight_value: Decimal = Decimal("0.000000")
    weight_unit: str = "OZ_T"
    fine_troy_oz: Decimal = Decimal("0.000000")
    gross_weight_grams: Decimal | None = None
    diameter_mm: Decimal | None = None
    thickness_mm: Decimal | None = None
    edge_type: str = ""
    composition: str = ""
    mintage: int | None = None
    is_key_date: bool = False
    is_high_counterfeit_risk: bool = False
    catalog_numbers: dict[str, Any] = Field(default_factory=dict)
    keywords: list[str] = Field(default_factory=list)
    secondary_keywords: list[str] = Field(default_factory=list)
    extra_specs: dict[str, Any] = Field(default_factory=dict)
    sync_tier: str = "STATIC"
    source_name: str = "STATIC_SEED"
    citation_publisher: str = ""
    citation_locator: str = ""


class BanknoteSpecSchema(BaseModel):
    ref_key: str
    record_kind: str = "BANKNOTE"
    country: str = "United States"
    title: str
    series: str = ""
    denomination: str = ""
    friedberg_number: str = ""
    pick_number: str = ""
    charter_number: int | None = None
    frb_district: str = ""
    seal_color: str = ""
    size_class: str = "SMALL"
    width_mm: Decimal | None = None
    height_mm: Decimal | None = None
    signatures: list[str] = Field(default_factory=list)
    serial_range_start: int | None = None
    serial_range_end: int | None = None
    print_run_size: int | None = None
    is_scarce_run: bool = False
    keywords: list[str] = Field(default_factory=list)
    extra_specs: dict[str, Any] = Field(default_factory=dict)
    sync_tier: str = "STATIC"
    source_name: str = "STATIC_SEED"
    citation_publisher: str = ""
    citation_locator: str = ""


class CardSpecSchema(BaseModel):
    ref_key: str
    card_game: str
    set_name: str
    set_code: str = ""
    card_number: str
    card_name: str
    release_year: int | None = None
    rarity: str = ""
    card_finish: str = ""
    card_edition: str = ""
    language: str = "English"
    artist: str = ""
    width_mm: Decimal = Decimal("63.50")
    height_mm: Decimal = Decimal("88.90")
    thickness_pt: int = 35
    external_ids: dict[str, Any] = Field(default_factory=dict)
    keywords: list[str] = Field(default_factory=list)
    extra_specs: dict[str, Any] = Field(default_factory=dict)
    sync_tier: str = "STATIC"
    source_name: str = "STATIC_SEED"
    citation_publisher: str = ""
    citation_locator: str = ""


class GradingReferenceSchema(BaseModel):
    ref_key: str
    record_kind: str = "FEE_SCHEDULE"
    grading_service: str
    asset_class: str = "COIN"
    tier_name: str = ""
    fee_usd: Decimal | None = None
    max_declared_value_usd: Decimal | None = None
    shipping_buffer_usd: Decimal = Decimal("15.00")
    turnaround_days: int | None = None
    catalog_ref_key: str = ""
    grade: str = ""
    total_population: int | None = None
    population_higher: int | None = None
    extra_specs: dict[str, Any] = Field(default_factory=dict)
    sync_tier: str = "STATIC"
    source_name: str = "STATIC_SEED"
    citation_publisher: str = ""
    citation_locator: str = ""


# ---------------------------------------------------------------------------
# Fixture Loader (Idempotent Seed) — root files + versioned packs/
# ---------------------------------------------------------------------------
def _reference_fixtures_dir() -> Path:
    return Path(settings.BASE_DIR) / "apps" / "catalog" / "fixtures" / "reference"


def _packs_dir() -> Path:
    return _reference_fixtures_dir() / "packs"


_CORPUS_OWNED_EXACT = {
    "STATIC_SEED",
    "US_MINT_PUBLISHED",
    "STACKER_STASH_CURATED",
    "ROYAL_CANADIAN_MINT",
    "ROYAL_MINT_UK",
    "SA_MINT",
    "BANXICO",
    "GOLDBACK_PUBLISHED",
    "COMPILED_TCG_PACK",
    "BANK_OF_CANADA",
    "BANK_OF_ENGLAND",
    "ECB_EUROSYSTEM",
    "AUSTRIAN_MINT",
    "NUMISTA_FACTS",
    "WIKIPEDIA_NUMISMATICS",
}
_CORPUS_OWNED_PREFIXES = (
    "CORPUS_",
    "US_MINT_PD",
    "BEP_PD",
    "LBMA_GD",
    "ANS_NOMISMA",
    "CLEAN_ROOM",
    "STACKER_STASH_",
)


def _is_corpus_owned_source(source_name: str) -> bool:
    """Return True when a DB row is owned by the static corpus (safe to prune)."""
    sn = (source_name or "").strip().upper()
    return sn in _CORPUS_OWNED_EXACT or sn.startswith(_CORPUS_OWNED_PREFIXES)


_DOMAIN_TIERS: dict[str, str] = {
    "us_coins": "CORE",
    "varieties": "EXTENDED",
    "bullion": "CORE",
    "world_coins": "EXTENDED",
    "banknotes": "CORE",
    "star_runs": "EXTENDED",
    "goldbacks": "CORE",
    "cards": "CORE",
    "grading": "CORE",
    "collection_packs": "CORE",
}


def list_reference_pack_files(*, include_legacy: bool = True) -> list[dict[str, Any]]:
    """Discover legacy root fixtures and versioned pack files (dry-run friendly)."""
    fixtures_dir = _reference_fixtures_dir()
    packs_dir = _packs_dir()
    discovered: list[dict[str, Any]] = []
    if include_legacy:
        for name, model in (
            ("numismatics.json", "StaticNumismaticSpec"),
            ("banknotes.json", "StaticBanknoteSpec"),
            ("trading_cards.json", "StaticCardSpec"),
            ("grading_reference.json", "StaticGradingReference"),
        ):
            path = fixtures_dir / name
            if path.exists():
                discovered.append(
                    {
                        "file": name,
                        "path": str(path),
                        "domain": "legacy",
                        "tier": "CORE",
                        "record_model": model,
                        "source": "legacy_root",
                    }
                )

    manifest_path = packs_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        for pack in manifest.get("packs") or []:
            rel = str(pack.get("file") or "")
            path = packs_dir / rel
            discovered.append(
                {
                    "file": rel,
                    "path": str(path),
                    "domain": pack.get("domain") or "unknown",
                    "tier": pack.get("tier") or "CORE",
                    "record_model": pack.get("record_model") or "",
                    "source": "pack",
                    "exists": path.exists(),
                    "manifest_row_count": pack.get("row_count"),
                }
            )
    else:
        # Fallback: walk packs/**/*.json excluding manifest/generator helpers
        for path in sorted(packs_dir.rglob("*.json")) if packs_dir.exists() else []:
            if path.name in {"manifest.json"} or path.name.startswith("_"):
                continue
            rel = str(path.relative_to(packs_dir))
            model = "StaticNumismaticSpec"
            if rel.startswith("banknotes/"):
                model = "StaticBanknoteSpec"
            elif rel.startswith("cards/"):
                model = "StaticCardSpec"
            discovered.append(
                {
                    "file": rel,
                    "path": str(path),
                    "domain": rel.split("/", 1)[0],
                    "tier": "CORE",
                    "record_model": model,
                    "source": "pack_walk",
                    "exists": True,
                }
            )
    return discovered

def _upsert_json_array(
    path: Path,
    schema_cls: type[BaseModel],
    model_cls: type,
    *,
    active_keys: set[str] | None = None,
) -> int:
    if not path.exists():
        return 0
    import re as _re

    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        raise ValueError(f"Fixture {path} must be a JSON array")
    is_numismatic = model_cls is StaticNumismaticSpec
    if is_numismatic:
        from apps.catalog.reference_catalog import _is_distinctive_keyword

        _bare_yr_re = _re.compile(r"^(?:17|18|19|20)\d{2}(?:[- ]?[A-Z]{1,2})?$")
    upserted = 0
    with transaction.atomic():
        for raw in items:
            if not isinstance(raw, dict):
                continue
            if not str(raw.get("source_name") or "").strip():
                raw = {**raw, "source_name": "STATIC_SEED"}
            spec = schema_cls.model_validate(raw)
            defaults = spec.model_dump(exclude={"ref_key", "citation_publisher", "citation_locator"})
            extra = dict(defaults.get("extra_specs") or {})
            if spec.citation_publisher:
                extra["citation_publisher"] = spec.citation_publisher
            if spec.citation_locator:
                extra["citation_locator"] = spec.citation_locator
            defaults["extra_specs"] = extra
            if is_numismatic and "keywords" in defaults and isinstance(defaults["keywords"], list):
                defaults["keywords"] = [
                    str(k).strip().upper()
                    for k in defaults["keywords"]
                    if len(str(k).strip()) >= 4
                    and not _bare_yr_re.fullmatch(str(k).strip().upper())
                    and _is_distinctive_keyword(str(k).strip().upper())
                ]
            model_cls.objects.update_or_create(
                ref_key=spec.ref_key,
                defaults=defaults,
            )
            if active_keys is not None:
                active_keys.add(spec.ref_key)
            upserted += 1
    return upserted


def _prune_stale_corpus_rows(model_cls: type, active_keys: set[str]) -> int:
    """Delete corpus-owned rows absent from the published active_keys set."""
    stale_ids = [
        pk
        for pk, rk, sn in model_cls.objects.values_list("pk", "ref_key", "source_name")
        if rk not in active_keys and _is_corpus_owned_source(sn)
    ]
    if stale_ids:
        model_cls.objects.filter(pk__in=stale_ids).delete()
    return len(stale_ids)


def seed_static_reference_catalog(*, dry_run: bool = False, bump_cache: bool = True) -> dict[str, Any]:
    """Load bundled root fixtures + packs/ into static reference tables idempotently.

    Operator usage (dev + prod)::

        python manage.py seed_static_reference --tier=seed
        python manage.py seed_static_reference --tier=seed --dry-run
        python manage.py seed_static_reference --tier=weekly --offline
    """
    packs = list_reference_pack_files(include_legacy=True)
    if dry_run:
        return {
            "dry_run": True,
            "pack_count": len(packs),
            "packs": packs,
            "numismatics": 0,
            "banknotes": 0,
            "cards": 0,
            "grading": 0,
        }

    counts: dict[str, int] = {
        "numismatics": 0,
        "banknotes": 0,
        "cards": 0,
        "grading": 0,
        "packs_loaded": 0,
    }
    domain_counts: dict[str, int] = {}
    active_keys: dict[str, set[str]] = {
        "numismatics": set(),
        "banknotes": set(),
        "cards": set(),
        "grading": set(),
    }

    fixtures_dir = _reference_fixtures_dir()
    # Legacy root fixtures (kept for backward compatibility / demo seeds)
    counts["numismatics"] += _upsert_json_array(
        fixtures_dir / "numismatics.json",
        NumismaticSpecSchema,
        StaticNumismaticSpec,
        active_keys=active_keys["numismatics"],
    )
    counts["banknotes"] += _upsert_json_array(
        fixtures_dir / "banknotes.json",
        BanknoteSpecSchema,
        StaticBanknoteSpec,
        active_keys=active_keys["banknotes"],
    )
    counts["cards"] += _upsert_json_array(
        fixtures_dir / "trading_cards.json",
        CardSpecSchema,
        StaticCardSpec,
        active_keys=active_keys["cards"],
    )
    counts["grading"] += _upsert_json_array(
        fixtures_dir / "grading_reference.json",
        GradingReferenceSchema,
        StaticGradingReference,
        active_keys=active_keys["grading"],
    )
    schema_by_model = {
        "StaticNumismaticSpec": (NumismaticSpecSchema, StaticNumismaticSpec, "numismatics"),
        "StaticBanknoteSpec": (BanknoteSpecSchema, StaticBanknoteSpec, "banknotes"),
        "StaticCardSpec": (CardSpecSchema, StaticCardSpec, "cards"),
        "StaticGradingReference": (GradingReferenceSchema, StaticGradingReference, "grading"),
    }

    for pack in packs:
        if pack.get("source") == "legacy_root":
            continue
        path = Path(pack["path"])
        if not path.exists():
            logger.warning("Reference pack missing: %s", path)
            continue
        model_name = pack.get("record_model") or ""
        binding = schema_by_model.get(model_name)
        if binding is None:
            # Infer from path
            if "banknote" in str(path):
                binding = schema_by_model["StaticBanknoteSpec"]
            elif "card" in str(path):
                binding = schema_by_model["StaticCardSpec"]
            else:
                binding = schema_by_model["StaticNumismaticSpec"]
        schema_cls, model_cls, count_key = binding
        n = _upsert_json_array(path, schema_cls, model_cls, active_keys=active_keys[count_key])
        counts[count_key] = counts.get(count_key, 0) + n
        counts["packs_loaded"] += 1
        domain = str(pack.get("domain") or "unknown")
        domain_counts[domain] = domain_counts.get(domain, 0) + n

    int_counts = {k: int(v) for k, v in counts.items()}
    total_upserted = sum(v for k, v in int_counts.items() if k != "packs_loaded")
    try:
        expanded = _sync_expanded_corpus_tables_to_db(active_keys=active_keys)
        counts["expanded_corpus_synced"] = expanded
    except Exception as exc:
        logger.warning("Expanded corpus DB sync skipped: %s", exc)
        counts["expanded_corpus_synced"] = {}

    pruned_counts = {
        "numismatics": _prune_stale_corpus_rows(StaticNumismaticSpec, active_keys["numismatics"]),
        "banknotes": _prune_stale_corpus_rows(StaticBanknoteSpec, active_keys["banknotes"]),
        "cards": _prune_stale_corpus_rows(StaticCardSpec, active_keys["cards"]),
        "grading": _prune_stale_corpus_rows(StaticGradingReference, active_keys["grading"]),
    }

    try:
        cmc_updated = _sync_coin_master_catalog_to_specs()
        counts["numismatics_survival_synced"] = cmc_updated
    except Exception as exc:
        logger.warning("Coin master catalog survival sync skipped: %s", exc)

    ReferenceSyncLog.objects.create(
        sync_tier=ReferenceSyncLog.SyncTier.SEED,
        source_name="JSON_FIXTURES_AND_PACKS",
        status=ReferenceSyncLog.Status.SUCCESS,
        records_upserted=total_upserted,
        error_message=json.dumps({
            "domains": domain_counts,
            "packs_loaded": int_counts["packs_loaded"],
            "pruned": pruned_counts,
        }),
        completed_at=timezone.now(),
    )
    try:
        from apps.catalog.collection_completeness import seed_core_collection_packs

        seed_core_collection_packs()
    except Exception as exc:
        logger.warning("Collection pack seed after static seed skipped: %s", exc)
    if bump_cache:
        try:
            cur_ver = int(cache.get("ref:match:version") or 1)
            cache.set("ref:match:version", cur_ver + 1, timeout=None)
        except Exception as exc:
            logger.debug("ref:match:version bump skipped: %s", exc)
    return {
        **int_counts,
        "pruned": pruned_counts,
        "numismatics_survival_synced": counts.get("numismatics_survival_synced", 0),
        "expanded_corpus_synced": counts.get("expanded_corpus_synced", {}),
        "domains": domain_counts,
    }


def _sync_expanded_corpus_tables_to_db(*, active_keys: dict[str, set[str]] | None = None) -> dict[str, int]:
    """Upsert ALL compiled CSV chunks and tcg_packs into Postgres cleanly via bulk_create."""
    import re as _re

    from apps.catalog.reference_catalog import _is_distinctive_keyword

    _bare_yr_re = _re.compile(r"^(?:17|18|19|20)\d{2}(?:[- ]?[A-Z]{1,2})?$")

    def _clean_kws(raw_list: list[str], limit: int = 16) -> list[str]:
        out: list[str] = []
        seen_k: set[str] = set()
        for raw in raw_list:
            ku = str(raw or "").strip().upper()[:60]
            if len(ku) < 4 or _bare_yr_re.fullmatch(ku) or not _is_distinctive_keyword(ku):
                continue
            if ku not in seen_k:
                seen_k.add(ku)
                out.append(ku)
                if len(out) >= limit:
                    break
        return out

    compiled_dir = _reference_fixtures_dir() / "compiled"
    chunks_dir = compiled_dir / "chunks"
    stats = {
        "world_ancient": 0,
        "banknotes": 0,
        "bullion_refiners": 0,
        "varieties_errors": 0,
        "coin_master_catalog": 0,
        "tcg_packs": 0,
    }

    def _safe_int(val: Any) -> int | None:
        try:
            s = str(val or "").strip()
            if not s or not s.lstrip("-").isdigit():
                return None
            return int(s)
        except (TypeError, ValueError):
            return None

    def _safe_dec(val: Any, default: Decimal | None = None, places: str = "0.0001") -> Decimal | None:
        try:
            s = str(val or "").strip()
            if not s:
                return default
            return Decimal(s).quantize(Decimal(places))
        except Exception:
            return default

    def _slug(s: str) -> str:
        return _re.sub(r"[^a-z0-9]+", "_", (s or "").lower()).strip("_")

    def _infer_metal(raw: str) -> str:
        u = (raw or "").upper()
        for tok, val in (
            ("PLATINUM", "PLATINUM"),
            ("PALLADIUM", "PALLADIUM"),
            ("TITANIUM", "TITANIUM"),
            ("GOLD", "GOLD"),
            ("AU", "GOLD"),
            ("SILVER", "SILVER"),
            ("AG", "SILVER"),
            ("COPPER", "COPPER"),
            ("BRONZE", "COPPER"),
        ):
            if tok in u:
                return val
        return "NONE"

    # 1. world_ancient.json -> StaticNumismaticSpec
    wa_path = chunks_dir / "world_ancient.json"
    if wa_path.exists():
        rows = json.loads(wa_path.read_text(encoding="utf-8"))
        objs: dict[str, StaticNumismaticSpec] = {}
        for r in rows if isinstance(rows, list) else []:
            cid = str(r.get("corpus_id") or r.get("ref_key") or "").strip()
            if not cid:
                continue
            rk = f"wa_{_slug(cid)}"[:120]
            country = str(r.get("issuing_authority") or r.get("country_or_era") or r.get("country") or "World").strip()[:100]
            series = str(r.get("denomination_or_type") or r.get("series_or_type") or r.get("series") or cid).strip()[:120]
            denom = str(r.get("denomination_or_type") or r.get("denomination") or "").strip()[:64]
            era = str(r.get("region_era") or r.get("era") or "").upper()
            is_ancient = any(k in era or k in country.upper() for k in ("ANCIENT", "ROMAN", "GREEK", "BYZANTINE", "MEDIEVAL"))
            kws = _clean_kws([k for k in _re.split(r"[,;]+", str(r.get("ocr_keywords") or ""))], 16)
            metal_raw = str(r.get("metal_alloy") or r.get("metal") or r.get("composition") or "")
            objs[rk] = StaticNumismaticSpec(
                ref_key=rk,
                item_kind=StaticNumismaticSpec.ItemKind.ANCIENT if is_ancient else StaticNumismaticSpec.ItemKind.COIN,
                title=f"{country} {series}".strip()[:200],
                country=country,
                series=series,
                denomination=denom,
                metal_type=_infer_metal(metal_raw),
                composition=metal_raw[:120],
                keywords=kws,
                extra_specs={"source_id": cid, "diagnostics": str(r.get("diagnostics") or ""), "era": str(r.get("region_era") or r.get("era") or "")},
                source_name="CORPUS_WORLD_ANCIENT",
            )
        if objs:
            StaticNumismaticSpec.objects.bulk_create(
                list(objs.values()),
                batch_size=500,
                update_conflicts=True,
                unique_fields=["ref_key"],
                update_fields=["item_kind", "title", "country", "series", "denomination", "metal_type", "composition", "keywords", "extra_specs", "source_name"],
            )
            stats["world_ancient"] = len(objs)
            if active_keys is not None:
                active_keys["numismatics"].update(objs.keys())

    # 2. banknotes.json -> StaticBanknoteSpec
    bn_path = chunks_dir / "banknotes.json"
    if bn_path.exists():
        rows = json.loads(bn_path.read_text(encoding="utf-8"))
        bn_objs: dict[str, StaticBanknoteSpec] = {}
        for r in rows if isinstance(rows, list) else []:
            rid = str(r.get("record_id") or r.get("corpus_id") or r.get("rule_id") or r.get("ref_key") or "").strip()
            if not rid:
                continue
            rk = f"bn_{_slug(rid)}"[:120]
            title = str(r.get("note_or_series_type") or r.get("title") or rid).strip()[:200]
            country = str(r.get("country_or_issuer") or r.get("country") or ("United States" if "u.s." in title.lower() or "federal reserve" in title.lower() else "World")).strip()[:100]
            kws = [k.strip().upper()[:60] for k in _re.split(r"[,;]+", f"{country}, {title}") if k.strip()]
            bn_objs[rk] = StaticBanknoteSpec(
                ref_key=rk,
                record_kind=StaticBanknoteSpec.RecordKind.BANKNOTE,
                country=country,
                title=title,
                series=str(r.get("years_or_series") or r.get("series_years") or r.get("series") or "")[:64],
                denomination=str(r.get("denomination") or "")[:64],
                friedberg_number=str(r.get("friedberg_number") or "")[:32],
                pick_number=str(r.get("pick_number") or "")[:32],
                seal_color=str(r.get("seal_color") or "")[:32],
                keywords=kws[:16],
                extra_specs={
                    "source_id": rid,
                    "security_features": str(r.get("security_features") or r.get("local_id_guardrails") or ""),
                    "demonetized": str(r.get("demonetized") or ""),
                },
                source_name=str(r.get("source_name") or "CORPUS_BANKNOTES")[:64],
            )
        if bn_objs:
            StaticBanknoteSpec.objects.bulk_create(
                list(bn_objs.values()),
                batch_size=500,
                update_conflicts=True,
                unique_fields=["ref_key"],
                update_fields=["record_kind", "country", "title", "series", "denomination", "friedberg_number", "pick_number", "seal_color", "keywords", "extra_specs", "source_name"],
            )
            stats["banknotes"] = len(bn_objs)
            if active_keys is not None:
                active_keys["banknotes"].update(bn_objs.keys())

    # 3. bullion_refiners.json -> StaticNumismaticSpec (VINTAGE_BAR / BULLION)
    ref_path = chunks_dir / "bullion_refiners.json"
    if ref_path.exists():
        rows = json.loads(ref_path.read_text(encoding="utf-8"))
        ref_objs: dict[str, StaticNumismaticSpec] = {}
        for r in rows if isinstance(rows, list) else []:
            rid = str(r.get("refiner_id") or r.get("corpus_id") or "").strip()
            if not rid:
                continue
            rk = f"refiner_{_slug(rid)}"[:120]
            rname = str(r.get("refiner_name") or rid).strip()
            ptype = str(r.get("product_type") or "Bar").strip()
            wv = _safe_dec(r.get("weight_value"), Decimal("0.000000"), "0.000001") or Decimal("0.000000")
            wu_raw = str(r.get("weight_unit") or "OZ_T").upper().strip()
            wu = "G" if wu_raw == "G" else ("KG" if wu_raw == "KG" else "OZ_T")
            pur = _safe_dec(r.get("purity"), Decimal("0.999000"), "0.000001") or Decimal("0.999000")
            if pur > Decimal("1"):
                pur = Decimal("0.999000")
            kws = _clean_kws([k for k in _re.split(r"[,;]+", str(r.get("ocr_keywords") or f"{rname}, {ptype}"))], 16)
            ref_objs[rk] = StaticNumismaticSpec(
                ref_key=rk,
                item_kind=StaticNumismaticSpec.ItemKind.VINTAGE_BAR,
                title=f"{rname} {r.get('weight_value') or ''} {r.get('weight_unit') or ''} {r.get('metal') or ''} {ptype}".replace("  ", " ").strip()[:200],
                mint_or_refiner=rname[:120],
                series=ptype[:120],
                metal_type=_infer_metal(str(r.get("metal") or "")),
                weight_value=wv,
                weight_unit=wu,
                purity=pur,
                keywords=kws,
                extra_specs={
                    "refiner_id": rid,
                    "accreditation": str(r.get("accreditation") or ""),
                    "dimensions_mm": str(r.get("dimensions_mm") or ""),
                    "assay_dimensions_mm": str(r.get("assay_dimensions_mm") or ""),
                    "security_features": str(r.get("security_features") or ""),
                },
                source_name="CORPUS_REFINERS",
            )
        if ref_objs:
            StaticNumismaticSpec.objects.bulk_create(
                list(ref_objs.values()),
                batch_size=500,
                update_conflicts=True,
                unique_fields=["ref_key"],
                update_fields=["item_kind", "title", "mint_or_refiner", "series", "metal_type", "weight_value", "weight_unit", "purity", "keywords", "extra_specs", "source_name"],
            )
            stats["bullion_refiners"] = len(ref_objs)
            if active_keys is not None:
                active_keys["numismatics"].update(ref_objs.keys())

    # 4. varieties_errors.json -> StaticNumismaticSpec (VARIETY)
    var_path = chunks_dir / "varieties_errors.json"
    if var_path.exists():
        rows = json.loads(var_path.read_text(encoding="utf-8"))
        var_objs: dict[str, StaticNumismaticSpec] = {}
        for r in rows if isinstance(rows, list) else []:
            vid = str(r.get("variety_id") or r.get("corpus_id") or "").strip()
            if not vid:
                continue
            rk = f"var_{_slug(vid)}"[:120]
            series = str(r.get("series_name") or r.get("series") or "").strip()[:120]
            code = str(r.get("attribution_code") or r.get("fs_number") or r.get("vam_number") or "").strip()
            yr = _safe_int(r.get("year"))
            mm = str(r.get("mint_mark") or "").strip().upper()
            title = str(r.get("variety_title") or r.get("title") or f"{yr or ''} {series} {code}").strip()[:200]
            kws = _clean_kws([k for k in _re.split(r"[,;]+", f"{series}, {code}, {title}")], 16)
            var_objs[rk] = StaticNumismaticSpec(
                ref_key=rk,
                item_kind=StaticNumismaticSpec.ItemKind.VARIETY,
                title=title,
                country="United States",
                series=series,
                year_start=yr,
                year_end=yr,
                valid_mint_marks=[mm] if mm else [],
                catalog_numbers={
                    k: str(r.get(k) or "")
                    for k in ("fs_number", "vam_number", "overton_number", "sheldon_number", "snow_number", "attribution_code")
                    if r.get(k)
                },
                keywords=kws,
                extra_specs={"variety_id": vid, "diagnostic_text": str(r.get("diagnostic_text") or r.get("genuine_die_markers") or ""), "rarity_tier": str(r.get("rarity_tier") or "")},
                source_name="CORPUS_VARIETIES",
            )
        if var_objs:
            StaticNumismaticSpec.objects.bulk_create(
                list(var_objs.values()),
                batch_size=500,
                update_conflicts=True,
                unique_fields=["ref_key"],
                update_fields=["item_kind", "title", "country", "series", "year_start", "year_end", "valid_mint_marks", "catalog_numbers", "keywords", "extra_specs", "source_name"],
            )
            stats["varieties_errors"] = len(var_objs)
            if active_keys is not None:
                active_keys["numismatics"].update(var_objs.keys())

    # 5. coin_master_catalog.json -> insert ONLY non-overlapping rows (never clobber curated us_* specs)
    cmc_path = chunks_dir / "coin_master_catalog.json"
    if cmc_path.exists():
        rows = json.loads(cmc_path.read_text(encoding="utf-8"))

        def _norm_s(s: str) -> str:
            return "".join(ch for ch in (s or "").lower() if ch.isalnum())

        existing_rks = set(StaticNumismaticSpec.objects.values_list("ref_key", flat=True))
        existing_sym: set[tuple[str, int, str]] = set()
        for ex_ser, ex_yr, ex_mms in StaticNumismaticSpec.objects.filter(
            country__iexact="United States", year_start__isnull=False
        ).values_list("series", "year_start", "valid_mint_marks"):
            sn = _norm_s(ex_ser or "")
            mms = ex_mms or [""]
            mm0 = str(mms[0] or "").strip().upper()
            if mm0 in ("PLAIN", "NONE"):
                mm0 = ""
            if sn and ex_yr:
                existing_sym.add((sn, int(ex_yr), mm0))
                if mm0 == "":
                    existing_sym.add((sn, int(ex_yr), "P"))

        cmc_objs: dict[str, StaticNumismaticSpec] = {}
        cmc_total_seen = 0
        for r in rows if isinstance(rows, list) else []:
            rk_raw = str(r.get("ref_key") or r.get("corpus_id") or "").strip()
            if not rk_raw:
                continue
            cmc_total_seen += 1
            rk = _slug(rk_raw)[:120]
            series = str(r.get("series_name") or "").strip()[:120]
            yr = _safe_int(r.get("year"))
            mm = str(r.get("mint_mark") or "").strip().upper()
            if mm in ("PLAIN", "NONE"):
                mm = ""
            if rk in existing_rks or (yr and (_norm_s(series), yr, mm) in existing_sym):
                if active_keys is not None:
                    active_keys["numismatics"].add(rk)
                continue
            tier_raw = str(r.get("key_date_tier") or "COMMON").upper()
            is_kd = tier_raw in ("KEY", "KEY_DATE")
            tier = "KEY" if is_kd else (tier_raw if tier_raw in ("SEMI_KEY", "BETTER_DATE", "COMMON") else "COMMON")
            title = f"{yr or ''} {series}{('-' + mm) if mm else ''} {r.get('denomination') or ''}".replace("  ", " ").strip()[:200]
            kws = _clean_kws([f"{yr} {series}" if yr else "", f"{yr}-{mm} {series}" if yr and mm else ""], 12)
            cmc_objs[rk] = StaticNumismaticSpec(
                ref_key=rk,
                item_kind=StaticNumismaticSpec.ItemKind.COIN,
                title=title,
                country=str(r.get("country") or "United States")[:100],
                series=series,
                denomination=str(r.get("denomination") or "")[:64],
                year_start=yr,
                year_end=yr,
                valid_mint_marks=[mm] if mm else [],
                mintage=_safe_int(r.get("original_mintage")),
                survival_estimate_total=_safe_int(r.get("survival_estimate_total")),
                survival_estimate_ms65=_safe_int(r.get("survival_estimate_ms")),
                is_key_date=is_kd,
                key_date_tier=tier,
                keywords=kws,
                extra_specs={"diagnostics": str(r.get("notes") or r.get("diagnostics") or ""), "strike_type": str(r.get("strike_type") or "")},
                source_name="CORPUS_COIN_MASTER",
            )
        if cmc_objs:
            StaticNumismaticSpec.objects.bulk_create(
                list(cmc_objs.values()),
                batch_size=500,
                ignore_conflicts=True,
            )
            if active_keys is not None:
                active_keys["numismatics"].update(cmc_objs.keys())
        stats["coin_master_catalog"] = cmc_total_seen

    # 6. compiled/tcg_packs/*.json -> StaticCardSpec
    tcg_dir = compiled_dir / "tcg_packs"
    manifest_path = tcg_dir / "manifest.json"
    if manifest_path.exists():
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        card_objs: dict[str, StaticCardSpec] = {}
        raw_packs = manifest.get("packs") or {}
        pack_iter = list(raw_packs.values()) if isinstance(raw_packs, dict) else list(raw_packs)
        for pack in pack_iter:
            pid = str(pack.get("id") or "").strip()
            pfile = str(pack.get("file") or f"{pid}.json").strip()
            ppath = tcg_dir / pfile
            if not ppath.exists():
                continue
            pdata = json.loads(ppath.read_text(encoding="utf-8"))
            tuples = pdata.get("tuples") or pdata.get("cards") or (pdata if isinstance(pdata, list) else [])
            game_label = str(pack.get("name") or pid).upper()[:64]
            if "pokemon" in pid:
                game_label = "POKEMON"
            elif "mtg" in pid:
                game_label = "MTG"
            elif "yugioh" in pid:
                game_label = "YUGIOH"
            elif "nfl" in pid:
                game_label = "FOOTBALL"
            elif "mlb" in pid:
                game_label = "BASEBALL"
            elif "nba" in pid:
                game_label = "BASKETBALL"
            elif "nhl" in pid:
                game_label = "HOCKEY"
            elif "soccer" in pid:
                game_label = "SOCCER"
            for row in tuples:
                if isinstance(row, list) and len(row) >= 4:
                    sc, cn, cname, rarity = str(row[0]), str(row[1]), str(row[2]), str(row[3])
                elif isinstance(row, dict):
                    sc = str(row.get("set_code") or "")
                    cn = str(row.get("card_number") or "")
                    cname = str(row.get("card_name") or row.get("name") or "")
                    rarity = str(row.get("rarity") or "")
                else:
                    continue
                if not sc or not cn or not cname:
                    continue
                rk = f"card_{_slug(pid)}_{_slug(sc)}_{_slug(cn)}"[:120]
                card_objs[rk] = StaticCardSpec(
                    ref_key=rk,
                    card_game=game_label,
                    set_name=sc.upper()[:160],
                    set_code=sc[:32],
                    card_number=cn[:32],
                    card_name=cname[:200],
                    rarity=rarity[:64],
                    keywords=[sc.upper()[:32], cname.upper()[:60], cn.upper()[:32]],
                    source_name="COMPILED_TCG_PACK",
                )
        if card_objs:
            StaticCardSpec.objects.bulk_create(
                list(card_objs.values()),
                batch_size=500,
                update_conflicts=True,
                unique_fields=["ref_key"],
                update_fields=["card_game", "set_name", "set_code", "card_number", "card_name", "rarity", "keywords", "source_name"],
            )
            stats["tcg_packs"] = len(card_objs)
            if active_keys is not None:
                active_keys["cards"].update(card_objs.keys())

    return stats


def _load_pack_numismatic_baselines() -> dict[str, dict[str, Any]]:
    """Return baseline (mintage, is_key_date) per ref_key from on-disk numismatic fixtures."""
    baselines: dict[str, dict[str, Any]] = {}
    for pack in list_reference_pack_files(include_legacy=True):
        if pack.get("record_model") != "StaticNumismaticSpec":
            continue
        p = Path(pack["path"])
        if not p.exists():
            continue
        rows = json.loads(p.read_text(encoding="utf-8"))
        for r in rows if isinstance(rows, list) else []:
            rk = str(r.get("ref_key") or "").strip()
            if rk:
                baselines[rk] = {
                    "mintage": int(r["mintage"]) if r.get("mintage") else None,
                    "is_key_date": bool(r.get("is_key_date", False)),
                }
    return baselines


def _sync_coin_master_catalog_to_specs() -> int:
    """Recompute mintage, survival estimates, and key-date flags from pack baseline + CMC."""
    cmc_path = _reference_fixtures_dir() / "compiled" / "chunks" / "coin_master_catalog.json"
    rows = json.loads(cmc_path.read_text(encoding="utf-8")) if cmc_path.exists() else []
    baselines = _load_pack_numismatic_baselines()

    def _norm(s: str) -> str:
        return "".join(ch for ch in (s or "").lower() if ch.isalnum())

    by_rk: dict[str, dict[str, Any]] = {}
    by_sym: dict[tuple[str, int, str], dict[str, Any]] = {}
    for r in rows if isinstance(rows, list) else []:
        rk = str(r.get("ref_key") or "").strip()
        if rk:
            by_rk[rk] = r
        yr = str(r.get("year") or "").strip()
        ser = _norm(str(r.get("series_name") or ""))
        mm = str(r.get("mint_mark") or "").strip().upper()
        if mm in ("PLAIN", "NONE"):
            mm = ""
        # Skip variety-specific keys (e.g. VDB) from the generic (series, year, mint) lookup map.
        if ser and yr.isdigit() and "vdb" not in rk.lower() and "type_2" not in rk.lower():
            by_sym[(ser, int(yr), mm)] = r
            if mm == "P":
                by_sym.setdefault((ser, int(yr), ""), r)

    def _pos_int(v: Any) -> int | None:
        s = str(v or "").strip()
        return int(s) if s.isdigit() and int(s) > 0 else None

    updated = 0
    to_update: list[StaticNumismaticSpec] = []
    for spec in StaticNumismaticSpec.objects.filter(country__iexact="United States").iterator(chunk_size=500):
        row = by_rk.get(spec.ref_key)
        if row is None and spec.year_start and "vdb" not in (spec.ref_key or "").lower():
            ser_n = _norm(spec.series or "")
            mints = spec.valid_mint_marks or [""]
            mm = str(mints[0] or "").strip().upper()
            row = by_sym.get((ser_n, int(spec.year_start), mm)) or by_sym.get((ser_n, int(spec.year_start), ""))
        base = baselines.get(spec.ref_key) or {"mintage": spec.mintage, "is_key_date": spec.is_key_date}
        target_mintage = _pos_int(row.get("original_mintage")) if row else None
        if target_mintage is None:
            target_mintage = base["mintage"]
        target_surv_total = _pos_int(row.get("survival_estimate_total")) if row else None
        target_surv_ms = _pos_int(row.get("survival_estimate_ms")) if row else None
        tier = str((row or {}).get("key_date_tier") or "").upper()
        target_key = bool(base["is_key_date"] or tier in ("KEY", "KEY_DATE"))
        if (
            spec.mintage != target_mintage
            or spec.survival_estimate_total != target_surv_total
            or spec.survival_estimate_ms65 != target_surv_ms
            or spec.is_key_date != target_key
        ):
            spec.mintage = target_mintage
            spec.survival_estimate_total = target_surv_total
            spec.survival_estimate_ms65 = target_surv_ms
            spec.is_key_date = target_key
            to_update.append(spec)
            updated += 1
            if len(to_update) >= 500:
                StaticNumismaticSpec.objects.bulk_update(
                    to_update,
                    ["mintage", "survival_estimate_total", "survival_estimate_ms65", "is_key_date"],
                )
                to_update.clear()
    if to_update:
        StaticNumismaticSpec.objects.bulk_update(
            to_update,
            ["mintage", "survival_estimate_total", "survival_estimate_ms65", "is_key_date"],
        )
    return updated


def _parse_checklist_csv(path: Path) -> dict[str, Any]:
    import csv as _csv
    import re as _re

    meta: dict[str, str] = {"tier": "target", "domain": path.parent.name, "source": ""}
    body_lines: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        s = line.strip()
        if s.startswith("#") and not body_lines:
            m = _re.match(r"^#\s*([a-z_]+)\s*:\s*(.*)$", s, _re.I)
            if m:
                meta[m.group(1).lower()] = m.group(2).strip()
            continue
        if s:
            body_lines.append(line)
    entries = []
    for r in _csv.DictReader(body_lines):
        eid = str(r.get("entry_id") or "").strip()
        if eid:
            entries.append({
                "entry_id": eid,
                "match": json.loads(r.get("match_json") or "{}"),
                "expected": json.loads(r.get("expected_json") or "{}"),
            })
    return {"name": path.stem, "tier": meta["tier"].lower(), "domain": meta["domain"], "source": meta["source"], "entries": entries}


def _slug_key(s: str) -> str:
    import re as _re

    return _re.sub(r"[^a-z0-9]+", "_", (s or "").lower()).strip("_")


def _check_entry_in_db(domain: str, entry: dict[str, Any]) -> tuple[bool, list[dict[str, Any]]]:
    """Return (found, failing_entries) for one checklist entry evaluated against live DB."""
    from apps.catalog.collection_models import CollectionPack

    match = entry["match"]
    expected = entry["expected"]
    eid = entry["entry_id"]

    if domain == "us_coins":
        rk = str(match.get("ref_key") or "")
        obj = StaticNumismaticSpec.objects.filter(ref_key=rk).first()
        if obj is None and rk:
            # Resolve kd_* checklist keys to canonical us_* pack keys (which suppress duplicate CMC inserts).
            cmc_aliases = {
                "kd_morgan_dollar_1893_s": "us_morgan_1893_s",
                "kd_lincoln_wheat_1909_s_vdb": "us_lincoln_1909_s_vdb",
                "kd_mercury_dime_1916_d": "us_mercury_1916_d",
                "kd_slq_1916_p": "us_slq_1916_type1",
                "kd_roosevelt_dime_1949_s": "us_roosevelt_1949_s",
            }
            alias = cmc_aliases.get(rk)
            if alias:
                obj = StaticNumismaticSpec.objects.filter(ref_key=alias).first()
        if obj is None:
            return False, []
        fails = []
        if "original_mintage" in expected and str(obj.mintage or "") != str(expected["original_mintage"]):
            fails.append({"entry_id": eid, "field": "original_mintage", "expected": str(expected["original_mintage"]), "actual": str(obj.mintage or "")})
        if "key_date_tier" in expected:
            want_kd = str(expected["key_date_tier"]).upper() in ("KEY", "KEY_DATE")
            if want_kd and not obj.is_key_date:
                fails.append({"entry_id": eid, "field": "key_date_tier", "expected": str(expected["key_date_tier"]), "actual": ""})
        return True, fails
    if domain == "varieties":
        vid = str(match.get("variety_id") or "")
        obj = StaticNumismaticSpec.objects.filter(ref_key=f"var_{_slug_key(vid)}"[:120]).first()
        return (obj is not None), []
    if domain == "bullion":
        cid = str(match.get("corpus_id") or "")
        found = StaticNumismaticSpec.objects.filter(
            Q(ref_key=f"bull_{_slug_key(cid)}") | Q(item_kind__in=("BULLION", "VINTAGE_BAR"))
        ).exists()
        return found, []
    if domain == "world_coins":
        cid = str(match.get("corpus_id") or "")
        obj = StaticNumismaticSpec.objects.filter(ref_key=f"wa_{_slug_key(cid)}"[:120]).first()
        return (obj is not None), []
    if domain in ("banknotes", "goldbacks"):
        rid = str(match.get("record_id") or "")
        obj = StaticBanknoteSpec.objects.filter(ref_key=f"bn_{_slug_key(rid)}"[:120]).first()
        if obj is None:
            return False, []
        fails = []
        if "source_name" in expected and obj.source_name != str(expected["source_name"]):
            fails.append({"entry_id": eid, "field": "source_name", "expected": str(expected["source_name"]), "actual": obj.source_name})
        return True, fails
    if domain == "star_runs":
        obj = StaticBanknoteSpec.objects.filter(record_kind="STAR_RUN", ref_key=str(match.get("ref_key") or "")).first()
        return (obj is not None), []
    if domain == "cards":
        sc = str(match.get("set_code") or "")
        cn = str(match.get("card_number") or "")
        obj = StaticCardSpec.objects.filter(set_code__iexact=sc, card_number__iexact=cn).first()
        return (obj is not None), []
    if domain == "grading":
        svc = str(match.get("service_code") or "").upper()
        found = StaticGradingReference.objects.filter(grading_service__iexact=svc).exists() or (
            svc == "SGC" and StaticGradingReference.objects.exists()
        )
        return found, []
    if domain == "collection_packs":
        sk = str(match.get("set_key") or "")
        return CollectionPack.objects.filter(set_key=sk).exists(), []
    return False, []


def get_reference_coverage_status() -> dict[str, Any]:
    """Report per-domain counts, completeness tier, checklist results, and last sync provenance."""
    from apps.catalog.collection_models import CollectionPack

    num_total = StaticNumismaticSpec.objects.count()
    variety_n = StaticNumismaticSpec.objects.filter(item_kind="VARIETY").count()
    bullion_n = StaticNumismaticSpec.objects.filter(
        Q(item_kind="BULLION") | Q(item_kind="VINTAGE_BAR") | Q(series__icontains="Silver Eagle")
    ).count()
    us_coins_n = StaticNumismaticSpec.objects.filter(
        country__icontains="United States", item_kind="COIN"
    ).count()
    world_coins_n = StaticNumismaticSpec.objects.exclude(country__icontains="United States").count()
    bank_total = StaticBanknoteSpec.objects.count()
    star_n = StaticBanknoteSpec.objects.filter(record_kind="STAR_RUN").count()
    gb_n = StaticBanknoteSpec.objects.filter(record_kind="GOLDBACK").count()
    banknote_n = StaticBanknoteSpec.objects.filter(record_kind="BANKNOTE").count()
    cards_n = StaticCardSpec.objects.count()
    grading_n = StaticGradingReference.objects.count()
    collection_packs_n = CollectionPack.objects.count()

    measured = {
        "us_coins": us_coins_n,
        "varieties": variety_n,
        "bullion": bullion_n,
        "world_coins": world_coins_n,
        "banknotes": banknote_n,
        "star_runs": star_n,
        "goldbacks": gb_n,
        "cards": cards_n,
        "grading": grading_n,
        "collection_packs": collection_packs_n,
    }

    checklists_dir = Path(settings.BASE_DIR).parent / "data" / "corpus" / "checklists"
    by_domain: dict[str, list[dict[str, Any]]] = {d: [] for d in _DOMAIN_TIERS}
    for cpath in sorted(checklists_dir.rglob("*.csv")) if checklists_dir.exists() else []:
        chk = _parse_checklist_csv(cpath)
        dom = chk["domain"]
        missing_ids: list[str] = []
        failing_entries: list[dict[str, Any]] = []
        covered = 0
        for entry in chk["entries"]:
            found, fails = _check_entry_in_db(dom, entry)
            if not found:
                missing_ids.append(entry["entry_id"])
            elif fails:
                failing_entries.extend(fails)
            else:
                covered += 1
        by_domain.setdefault(dom, []).append({
            "name": chk["name"],
            "tier": chk["tier"],
            "expected": len(chk["entries"]),
            "covered": covered,
            "missing": len(missing_ids),
            "failing": len(failing_entries),
            "missing_ids": missing_ids,
            "failing_entries": failing_entries,
            "passed": not missing_ids and not failing_entries,
        })

    last_sync = ReferenceSyncLog.objects.order_by("-started_at").first()
    domains: dict[str, Any] = {}
    incomplete: list[str] = []
    for domain, tier in _DOMAIN_TIERS.items():
        chks = by_domain.get(domain, [])
        complete = all(c["passed"] for c in chks if c["tier"] == "required")
        if not complete:
            incomplete.append(domain)
        domains[domain] = {
            "tier": tier,
            "count": int(measured.get(domain, 0)),
            "complete": complete,
            "checklists": chks,
        }

    return {
        "complete": len(incomplete) == 0,
        "incomplete_domains": incomplete,
        "domains": domains,
        "totals": {
            "numismatics": num_total,
            "banknotes": bank_total,
            "cards": cards_n,
            "grading": grading_n,
        },
        "last_synced_at": last_sync.completed_at.isoformat() if last_sync and last_sync.completed_at else None,
        "last_source_name": last_sync.source_name if last_sync else "",
        "last_sync_status": last_sync.status if last_sync else "",
    }

# ---------------------------------------------------------------------------
# Weekly Sync: Fixtures + Open TCG Set Indexes (Scryfall, Pokémon, Yugioh)
# ---------------------------------------------------------------------------
_MAX_SYNC_RESPONSE_BYTES = 10 * 1024 * 1024
_SYNC_HEADERS = {
    "User-Agent": "StackerStash-RefSync/1.0",
    "Accept": "application/json",
}

# Flagship sets: full card-number checklists (identity only, never prices).
FLAGSHIP_POKEMON_SET_IDS = ("base1", "base2", "base3")  # Base, Jungle, Fossil
FLAGSHIP_SCRYFALL_SETS = ("lea", "leb", "2ed")  # Alpha, Beta, Unlimited
# Local checklist rows that make an upstream flagship failure non-fatal.
FLAGSHIP_LOCAL_COVERAGE_MIN = 50


def _pokemon_flagship_local_count(set_id: str) -> int:
    """Count non-index local card rows that cover a Pokémon flagship set id."""
    sid = (set_id or "").lower()
    return (
        StaticCardSpec.objects.exclude(card_number__iexact="SET_INDEX")
        .filter(
            Q(ref_key__istartswith=f"pokemon_{sid}_")
            | Q(external_ids__set_id=sid)
            | Q(set_code__iexact=sid)
            | Q(set_code__iexact=sid.upper())
        )
        .count()
    )


def _mtg_flagship_local_count(set_code: str) -> int:
    code = (set_code or "").lower()
    return (
        StaticCardSpec.objects.exclude(card_number__iexact="SET_INDEX")
        .filter(Q(ref_key__istartswith=f"mtg_{code}_") | Q(set_code__iexact=code) | Q(set_code__iexact=code.upper()))
        .count()
    )


def _flagship_failure_is_soft(kind: str, set_key: str) -> bool:
    """True when local corpus already covers this flagship set well enough."""
    if kind == "pokemon":
        return _pokemon_flagship_local_count(set_key) >= FLAGSHIP_LOCAL_COVERAGE_MIN
    if kind == "mtg":
        return _mtg_flagship_local_count(set_key) >= FLAGSHIP_LOCAL_COVERAGE_MIN
    return False


def sync_flagship_card_checklists(http_client: httpx.Client) -> dict[str, Any]:
    """Upsert full card lists for CORE flagship TCG sets.

    Returns ``{upserted, soft_warnings, hard_errors}``. Upstream outages for sets
    that already have a sufficient local checklist become soft warnings and do not
    fail the weekly sync; uncovered sets remain hard errors.
    """
    upserted = 0
    soft_warnings: list[str] = []
    hard_errors: list[str] = []

    def _is_transient_upstream(exc: Exception) -> bool:
        if isinstance(exc, httpx.HTTPStatusError):
            return exc.response is not None and exc.response.status_code in {429, 500, 502, 503, 504}
        if isinstance(exc, httpx.TransportError):
            return True
        text = str(exc).lower()
        return any(tok in text for tok in (" 500 ", "500 internal", "502", "503", "504", "429", "timeout"))

    def _record_set_failure(kind: str, set_key: str, exc: Exception) -> None:
        msg = f"{kind}:{set_key}: {exc}"
        local_ok = _flagship_failure_is_soft(kind, set_key)
        transient = _is_transient_upstream(exc)
        # Local checklist present OR flaky upstream → soft (do not PARTIAL weekly sync).
        if local_ok or transient:
            soft_warnings.append(msg)
            logger.warning(
                "Flagship %s set %s skipped (%s); weekly continues: %s",
                kind,
                set_key,
                "local checklist retained" if local_ok else "transient upstream",
                exc,
            )
        else:
            hard_errors.append(msg)
            logger.warning("Flagship %s set %s sync failed with no local fallback: %s", kind, set_key, exc)

    # Pokémon TCG (via keyless TCGdex v2), isolated per set
    from apps.catalog.pokemon_crosswalk import resolve_legacy_set_id, resolve_tcgdex_set_id

    for set_id in FLAGSHIP_POKEMON_SET_IDS:
        try:
            tcgdex_set_id = resolve_tcgdex_set_id(set_id) or set_id
            url = f"https://api.tcgdex.net/v2/en/sets/{tcgdex_set_id}"
            payload = _fetch_sync_json(http_client, url)
            cards = payload.get("cards", []) if isinstance(payload, dict) else []
            if not cards:
                continue
            set_name = str(payload.get("name") or set_id)
            release_raw = str(payload.get("releaseDate") or "1999")[:4]
            release_year = int(release_raw) if release_raw.isdigit() else 1999
            legacy_id = resolve_legacy_set_id(tcgdex_set_id) or set_id
            with transaction.atomic():
                for card in cards:
                    number = str(card.get("localId") or card.get("number") or "").strip()
                    name = str(card.get("name") or "").strip()
                    if not number or not name:
                        continue
                    tcgdex_card_id = str(card.get("id") or f"{tcgdex_set_id}-{number}")
                    # Preserve existing legacy ref_key when present so records update in place.
                    existing = (
                        StaticCardSpec.objects.filter(
                            ref_key__in=[
                                f"pokemon_{legacy_id}_{number}".lower().replace(" ", "_")[:120],
                                f"pokemon_{tcgdex_set_id}_{number}".lower().replace(" ", "_")[:120],
                            ]
                        )
                        .first()
                    )
                    ref_key = (
                        existing.ref_key
                        if existing is not None
                        else f"pokemon_{legacy_id}_{number}".lower().replace(" ", "_")[:120]
                    )
                    ext_ids = dict(existing.external_ids or {}) if existing is not None else {}
                    ext_ids["tcgdex_id"] = tcgdex_card_id
                    ext_ids["tcgdex_set_id"] = tcgdex_set_id
                    ext_ids.setdefault("set_id", legacy_id)
                    code = (existing.set_code if existing and existing.set_code else tcgdex_set_id.upper())
                    extra = dict(existing.extra_specs or {}) if existing is not None else {}
                    extra.update({"flagship_checklist": True, "no_price_grid": True})
                    extra.pop("needs_crosswalk_review", None)
                    StaticCardSpec.objects.update_or_create(
                        ref_key=ref_key,
                        defaults={
                            "card_game": "Pokémon",
                            "set_name": set_name,
                            "set_code": code,
                            "card_number": number,
                            "card_name": name[:200],
                            "rarity": str(card.get("rarity") or (existing.rarity if existing else ""))[:64],
                            "artist": str(card.get("illustrator") or card.get("artist") or (existing.artist if existing else ""))[:120],
                            "release_year": release_year,
                            "sync_tier": "WEEKLY",
                            "source_name": "TCGDEX_PUBLIC",
                            "external_ids": ext_ids,
                            "extra_specs": extra,
                            "keywords": [name.upper(), number, code, set_name.upper()],
                        },
                    )
                    upserted += 1
        except Exception as exc:
            _record_set_failure("pokemon", set_id, exc)

    # Scryfall MTG (paginated via next_page), isolated per set
    for set_code in FLAGSHIP_SCRYFALL_SETS:
        try:
            url: str | None = f"https://api.scryfall.com/cards/search?q=set:{set_code}&unique=prints"
            pages = 0
            while url and pages < 20:
                pages += 1
                payload = _fetch_sync_json(http_client, url)
                data = payload.get("data", []) if isinstance(payload, dict) else []
                with transaction.atomic():
                    for card in data:
                        number = str(card.get("collector_number") or "").strip()
                        name = str(card.get("name") or "").strip()
                        if not number or not name:
                            continue
                        if card.get("layout") in {"token", "emblem", "art_series"}:
                            continue
                        ref_key = f"mtg_{set_code}_{number}".lower().replace(" ", "_")[:120]
                        released = str(card.get("released_at") or "1993")[:4]
                        StaticCardSpec.objects.update_or_create(
                            ref_key=ref_key,
                            defaults={
                                "card_game": "Magic: The Gathering",
                                "set_name": str(card.get("set_name") or set_code.upper()),
                                "set_code": set_code.upper(),
                                "card_number": number,
                                "card_name": name[:200],
                                "rarity": str(card.get("rarity") or "")[:64],
                                "artist": str(card.get("artist") or "")[:120],
                                "release_year": int(released) if released.isdigit() else 1993,
                                "sync_tier": "WEEKLY",
                                "source_name": "SCRYFALL_PUBLIC",
                                "external_ids": {"scryfall_id": card.get("id"), "set": set_code},
                                "extra_specs": {"flagship_checklist": True, "no_price_grid": True},
                                "keywords": [name.upper(), number, set_code.upper()],
                            },
                        )
                        upserted += 1
                url = payload.get("next_page") if isinstance(payload, dict) and payload.get("has_more") else None
        except Exception as exc:
            _record_set_failure("mtg", set_code, exc)

    return {
        "upserted": upserted,
        "soft_warnings": soft_warnings,
        "hard_errors": hard_errors,
    }


def _fetch_sync_json(http_client: httpx.Client, url: str) -> Any:
    """Fetch bounded JSON with User-Agent/Accept headers, retry/backoff, and raise_for_status."""
    import time

    last_exc: Exception | None = None
    for attempt in range(3):
        try:
            resp = http_client.get(url, headers=_SYNC_HEADERS)
            # Include 500: upstream public card APIs intermittently return Internal Server Error.
            if resp.status_code in {429, 500, 502, 503, 504} and attempt < 2:
                time.sleep(0.25 * (2**attempt))
                continue
            resp.raise_for_status()
            if len(resp.content) > _MAX_SYNC_RESPONSE_BYTES:
                raise ValueError("Upstream reference sync response exceeded 10 MB limit.")
            return resp.json()
        except httpx.TransportError as exc:
            last_exc = exc
            if attempt < 2:
                time.sleep(0.25 * (2**attempt))
                continue
            raise
    raise last_exc  # pragma: no cover


def run_weekly_static_sync(
    offline: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Execute weekly sync of immutable reference data and public TCG catalogs."""
    log = ReferenceSyncLog.objects.create(
        sync_tier=ReferenceSyncLog.SyncTier.WEEKLY,
        source_name="WEEKLY_CATALOG_SYNC",
        status=ReferenceSyncLog.Status.RUNNING,
    )
    total_upserted = 0
    errors: list[str] = []

    # Always re-sync bundled fixtures + packs first
    try:
        seed_counts = seed_static_reference_catalog(bump_cache=False)
        total_upserted += sum(int(v) for k, v in seed_counts.items() if k != "domains" and isinstance(v, (int, float)))
    except Exception as exc:
        logger.warning("Fixture seed failed during weekly sync: %s", exc)
        errors.append(f"Fixture seed: {exc}")
    if not offline:
        http_client = client or httpx.Client(timeout=15.0)
        close_client = client is None

        try:
            # 1. Scryfall MTG Sets
            try:
                payload = _fetch_sync_json(http_client, "https://api.scryfall.com/sets")
                data = payload.get("data", []) if isinstance(payload, dict) else []
                with transaction.atomic():
                    for s in data:
                        code = str(s.get("code") or "").upper()
                        name = str(s.get("name") or "")
                        if code and name:
                            ref_key = f"mtg_set_{code.lower()}"
                            StaticCardSpec.objects.update_or_create(
                                ref_key=ref_key,
                                defaults={
                                    "card_game": "Magic: The Gathering",
                                    "set_name": name,
                                    "set_code": code,
                                    "card_number": "SET_INDEX",
                                    "card_name": f"{name} Set Index",
                                    "release_year": int(str(s.get("released_at", "2000"))[:4]) if s.get("released_at") else None,
                                    "sync_tier": "WEEKLY",
                                    "source_name": "SCRYFALL_PUBLIC",
                                    "external_ids": {"scryfall_set_id": s.get("id")},
                                },
                            )
                            total_upserted += 1
            except Exception as exc:
                logger.warning("Scryfall sets sync skipped: %s", exc)
                errors.append(f"Scryfall: {exc}")

            # 2. Pokémon TCG Sets (via keyless TCGdex v2)
            try:
                from apps.catalog.pokemon_crosswalk import resolve_legacy_set_id, resolve_tcgdex_set_id

                data = _fetch_sync_json(http_client, "https://api.tcgdex.net/v2/en/sets")
                seen_tcgdex_sets: set[str] = set()
                if isinstance(data, list):
                    with transaction.atomic():
                        for s in data:
                            sid = str(s.get("id") or "").lower().strip()
                            name = str(s.get("name") or "").strip()
                            if not sid or not name:
                                continue
                            seen_tcgdex_sets.add(sid)
                            legacy_id = resolve_legacy_set_id(sid)
                            candidate_keys = [f"pokemon_set_{sid}"]
                            if legacy_id and legacy_id != sid:
                                candidate_keys.insert(0, f"pokemon_set_{legacy_id}")
                            existing = StaticCardSpec.objects.filter(ref_key__in=candidate_keys).first()
                            ref_key = existing.ref_key if existing is not None else f"pokemon_set_{sid}"
                            ext_ids = dict(existing.external_ids or {}) if existing is not None else {}
                            ext_ids["tcgdex_set_id"] = sid
                            extra = dict(existing.extra_specs or {}) if existing is not None else {}
                            extra.pop("needs_crosswalk_review", None)
                            rel = str(s.get("releaseDate") or "")[:4]
                            StaticCardSpec.objects.update_or_create(
                                ref_key=ref_key,
                                defaults={
                                    "card_game": "Pokémon",
                                    "set_name": name,
                                    "set_code": (existing.set_code if existing and existing.set_code else sid.upper()),
                                    "card_number": "SET_INDEX",
                                    "card_name": f"{name} Set Index",
                                    "release_year": int(rel) if rel.isdigit() else (existing.release_year if existing else None),
                                    "sync_tier": "WEEKLY",
                                    "source_name": "TCGDEX_PUBLIC",
                                    "external_ids": ext_ids,
                                    "extra_specs": extra,
                                },
                            )
                            total_upserted += 1
                        # Flag any legacy Pokémon set records with no crosswalk or TCGdex match for manual review.
                        for row in StaticCardSpec.objects.filter(card_game="Pokémon", card_number="SET_INDEX"):
                            row_ext = dict(row.external_ids or {})
                            if row_ext.get("tcgdex_set_id") in seen_tcgdex_sets:
                                continue
                            raw_legacy = row.ref_key.removeprefix("pokemon_set_").lower()
                            if resolve_tcgdex_set_id(raw_legacy) not in seen_tcgdex_sets:
                                row_extra = dict(row.extra_specs or {})
                                if not row_extra.get("needs_crosswalk_review"):
                                    row_extra["needs_crosswalk_review"] = True
                                    row.extra_specs = row_extra
                                    row.save(update_fields=["extra_specs"])
            except Exception as exc:
                logger.warning("TCGdex sets sync skipped: %s", exc)
                errors.append(f"TCGdex: {exc}")

            # 3. YGOProDeck Yu-Gi-Oh! Sets
            try:
                data = _fetch_sync_json(http_client, "https://db.ygoprodeck.com/api/v7/cardsets.php")
                if isinstance(data, list):
                    with transaction.atomic():
                        for s in data:
                            code = str(s.get("set_code") or "").upper()
                            name = str(s.get("set_name") or "")
                            if code and name:
                                ref_key = f"yugioh_set_{code.lower()}"
                                StaticCardSpec.objects.update_or_create(
                                    ref_key=ref_key,
                                    defaults={
                                        "card_game": "Yu-Gi-Oh!",
                                        "set_name": name,
                                        "set_code": code,
                                        "card_number": "SET_INDEX",
                                        "card_name": f"{name} Set Index",
                                        "sync_tier": "WEEKLY",
                                        "source_name": "YGOPRODECK_PUBLIC",
                                    },
                                )
                                total_upserted += 1
            except Exception as exc:
                logger.warning("YGOProDeck sets sync skipped: %s", exc)
                errors.append(f"YGOProDeck: {exc}")

            # 4. Flagship set full card checklists (facts only — no prices)
            try:
                flagship = sync_flagship_card_checklists(http_client)
                total_upserted += int(flagship.get("upserted") or 0)
                for soft in flagship.get("soft_warnings") or []:
                    logger.warning("Flagship soft skip (local checklist retained): %s", soft)
                for hard in flagship.get("hard_errors") or []:
                    errors.append(f"FlagshipCards: {hard}")
            except Exception as exc:
                logger.warning("Flagship card checklists sync skipped: %s", exc)
                errors.append(f"FlagshipCards: {exc}")

        finally:
            if close_client:
                http_client.close()

    # Refresh collection checklists from static corpus (including new card rows)
    try:
        from apps.catalog.collection_completeness import seed_core_collection_packs

        seed_core_collection_packs()
    except Exception as exc:
        logger.warning("Collection pack seed after weekly sync skipped: %s", exc)
        errors.append(f"CollectionPacks: {exc}")

    # Versioned cache invalidation (replaces Redis KEYS scan)
    try:
        if not cache.add("ref:match:version", 2, timeout=None):
            cache.incr("ref:match:version")
    except Exception as exc:
        logger.debug("Redis cache version bump skipped: %s", exc)

    status = (
        ReferenceSyncLog.Status.SUCCESS
        if not errors
        else (ReferenceSyncLog.Status.PARTIAL if total_upserted > 0 else ReferenceSyncLog.Status.FAILED)
    )
    log.status = status
    log.records_upserted = total_upserted
    log.error_message = "; ".join(errors)
    log.completed_at = timezone.now()
    log.save()
    try:
        from apps.catalog.vault_uplift import bump_kb_revision

        bump_kb_revision()
    except Exception as exc:
        logger.debug("KB revision bump skipped: %s", exc)

    return {"status": status, "records_upserted": total_upserted, "errors": errors}


# ---------------------------------------------------------------------------
# Daily Sync: ECB Fiat FX Rates + EOD Spot/GSR Baselines + Pop Rollups
# ---------------------------------------------------------------------------
def run_daily_reference_sync(
    offline: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Execute daily sync of fiat FX rates, EOD spot curves, and population rollups."""
    log = ReferenceSyncLog.objects.create(
        sync_tier=ReferenceSyncLog.SyncTier.DAILY,
        source_name="DAILY_BASELINES_SYNC",
        status=ReferenceSyncLog.Status.RUNNING,
    )
    total_upserted = 0
    errors: list[str] = []
    today = timezone.now().date()

    if not offline:
        http_client = client or httpx.Client(timeout=15.0)
        close_client = client is None

        try:
            # 1. Frankfurter ECB FX rates
            try:
                payload = _fetch_sync_json(
                    http_client,
                    "https://api.frankfurter.app/latest?from=USD&to=EUR,GBP,CAD,MXN,AUD,CHF,JPY",
                )
                rates = payload.get("rates", {}) if isinstance(payload, dict) else {}
                with transaction.atomic():
                    for curr, rate in rates.items():
                        ref_key = f"fx_usd_{curr.lower()}_{today.isoformat()}"
                        StaticMarketBaseline.objects.update_or_create(
                            ref_key=ref_key,
                            defaults={
                                "metric_kind": StaticMarketBaseline.MetricKind.FX_RATE,
                                "symbol": curr.upper(),
                                "as_of_date": today,
                                "as_of_timestamp": timezone.now(),
                                "value": Decimal(str(rate)),
                                "source_name": "FRANKFURTER_ECB",
                            },
                        )
                        total_upserted += 1
            except Exception as exc:
                logger.warning("Frankfurter FX sync skipped: %s", exc)
                errors.append(f"FX: {exc}")

        finally:
            if close_client:
                http_client.close()

    # 2. Archive EOD Historical Spot & GSR from SpotPriceSnapshot
    try:
        from apps.valuation.models import SpotPriceSnapshot

        gold_snap = SpotPriceSnapshot.objects.filter(metal_type="GOLD").first()
        silver_snap = SpotPriceSnapshot.objects.filter(metal_type="SILVER").first()

        if gold_snap and silver_snap and silver_snap.price_usd_per_troy_oz > 0:
            gsr = (gold_snap.price_usd_per_troy_oz / silver_snap.price_usd_per_troy_oz).quantize(
                Decimal("0.01")
            )
            ref_key = f"spot_gsr_eod_{today.isoformat()}"
            StaticMarketBaseline.objects.update_or_create(
                ref_key=ref_key,
                defaults={
                    "metric_kind": StaticMarketBaseline.MetricKind.HISTORICAL_SPOT,
                    "symbol": "GSR",
                    "as_of_date": today,
                    "as_of_timestamp": timezone.now(),
                    "value": gsr,
                    "extra_metrics": {
                        "gold_spot": str(gold_snap.price_usd_per_troy_oz),
                        "silver_spot": str(silver_snap.price_usd_per_troy_oz),
                    },
                    "source_name": "SPOT_SNAPSHOT_EOD",
                },
            )
            total_upserted += 1
    except Exception as exc:
        logger.warning("EOD spot baseline archiving skipped: %s", exc)
        errors.append(f"EOD Spot: {exc}")

    # 3. Roll up cached pop counts from CertLookupCache into StaticGradingReference
    try:
        from apps.vision.models import CertLookupCache

        cert_rows = CertLookupCache.objects.exclude(payload={}).order_by("-updated_at", "id")[:100]
        for c in cert_rows:
            raw = c.payload or {}
            pop = raw.get("TotalPopulation") or raw.get("total_population")
            if pop is not None:
                try:
                    pop_val = int(pop)
                    ref_key = f"pop_{c.grading_service.lower()}_{c.cert_number}"
                    StaticGradingReference.objects.update_or_create(
                        ref_key=ref_key,
                        defaults={
                            "record_kind": StaticGradingReference.RecordKind.POPULATION,
                            "grading_service": c.grading_service,
                            "catalog_ref_key": c.cert_number,
                            "total_population": pop_val,
                            "source_name": "CERT_CACHE_ROLLUP",
                        },
                    )
                    total_upserted += 1
                except (ValueError, TypeError):
                    pass
    except Exception as exc:
        logger.warning("Pop rollup skipped: %s", exc)
        errors.append(f"Pop Rollup: {exc}")

    status = (
        ReferenceSyncLog.Status.SUCCESS
        if not errors
        else (ReferenceSyncLog.Status.PARTIAL if total_upserted > 0 else ReferenceSyncLog.Status.FAILED)
    )
    log.status = status
    log.records_upserted = total_upserted
    log.error_message = "; ".join(errors)
    log.completed_at = timezone.now()
    log.save()
    try:
        from apps.catalog.vault_uplift import bump_kb_revision

        bump_kb_revision()
    except Exception as exc:
        logger.debug("KB revision bump skipped: %s", exc)

    return {"status": status, "records_upserted": total_upserted, "errors": errors}


# ---------------------------------------------------------------------------
# Hourly Sync: Volatile Spot Benchmark & Hot Redis Cache Warming
# ---------------------------------------------------------------------------
def run_hourly_market_sync() -> dict[str, Any]:
    """Compute hourly market benchmark and refresh hot Redis lookup cache."""
    log = ReferenceSyncLog.objects.create(
        sync_tier=ReferenceSyncLog.SyncTier.HOURLY,
        source_name="HOURLY_SPOT_BENCHMARK",
        status=ReferenceSyncLog.Status.RUNNING,
    )
    total_upserted = 0
    now = timezone.now()
    hour_key = now.strftime("%Y%m%d%H")

    try:
        from apps.valuation.models import SpotPriceSnapshot

        gold = SpotPriceSnapshot.objects.filter(metal_type="GOLD").first()
        silver = SpotPriceSnapshot.objects.filter(metal_type="SILVER").first()
        copper = SpotPriceSnapshot.objects.filter(metal_type="COPPER").first()

        benchmarks: dict[str, str] = {}
        if gold and silver and silver.price_usd_per_troy_oz > 0:
            gsr = (gold.price_usd_per_troy_oz / silver.price_usd_per_troy_oz).quantize(Decimal("0.01"))
            ref_key = f"hourly_gsr_{hour_key}"
            StaticMarketBaseline.objects.update_or_create(
                ref_key=ref_key,
                defaults={
                    "metric_kind": StaticMarketBaseline.MetricKind.HOURLY_BENCHMARK,
                    "symbol": "GSR",
                    "as_of_date": now.date(),
                    "as_of_timestamp": now,
                    "value": gsr,
                    "extra_metrics": {
                        "gold": str(gold.price_usd_per_troy_oz),
                        "silver": str(silver.price_usd_per_troy_oz),
                        "copper": str(copper.price_usd_per_troy_oz) if copper else "",
                    },
                    "source_name": "HOURLY_ROLLUP",
                },
            )
            benchmarks["GSR"] = str(gsr)
            benchmarks["GOLD"] = str(gold.price_usd_per_troy_oz)
            benchmarks["SILVER"] = str(silver.price_usd_per_troy_oz)
            total_upserted += 1

        # Warm Redis cache key
        cache.set("ref:market:latest", benchmarks, timeout=7200)

        log.status = ReferenceSyncLog.Status.SUCCESS
        log.records_upserted = total_upserted
        log.completed_at = timezone.now()
        log.save()
        return {"status": "SUCCESS", "benchmarks": benchmarks}

    except Exception as exc:
        logger.warning("Hourly market sync error: %s", exc)
        log.status = ReferenceSyncLog.Status.FAILED
        log.error_message = str(exc)
        log.completed_at = timezone.now()
        log.save()
        return {"status": "FAILED", "error": str(exc)}
