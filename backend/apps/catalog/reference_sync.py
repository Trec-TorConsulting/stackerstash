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


# ---------------------------------------------------------------------------
# Fixture Loader (Idempotent Seed) — root files + versioned packs/
# ---------------------------------------------------------------------------
def _reference_fixtures_dir() -> Path:
    return Path(settings.BASE_DIR) / "apps" / "catalog" / "fixtures" / "reference"


def _packs_dir() -> Path:
    return _reference_fixtures_dir() / "packs"


# Completeness gates: demo-only DBs fail; post-guru-pack load should pass CORE domains.
COVERAGE_THRESHOLDS: dict[str, dict[str, Any]] = {
    "us_coins": {"tier": "CORE", "min_rows": 800, "model": "numismatics"},
    "varieties": {"tier": "EXTENDED", "min_rows": 10, "model": "numismatics_variety"},
    "bullion": {"tier": "CORE", "min_rows": 200, "model": "numismatics_bullion"},
    "banknotes": {"tier": "CORE", "min_rows": 20, "model": "banknotes"},
    "star_runs": {"tier": "EXTENDED", "min_rows": 5, "model": "banknotes_star"},
    "goldbacks": {"tier": "CORE", "min_rows": 20, "model": "banknotes_goldback"},
    "cards": {"tier": "CORE", "min_rows": 50, "model": "cards"},
    "grading": {"tier": "CORE", "min_rows": 5, "model": "grading"},
    "collection_packs": {"tier": "CORE", "min_rows": 15, "model": "collection_packs"},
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

def _upsert_json_array(path: Path, schema_cls: type[BaseModel], model_cls: type) -> int:
    if not path.exists():
        return 0
    items = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(items, list):
        raise ValueError(f"Fixture {path} must be a JSON array")
    upserted = 0
    with transaction.atomic():
        for raw in items:
            if not isinstance(raw, dict):
                continue
            if not str(raw.get("source_name") or "").strip():
                raw = {**raw, "source_name": "STATIC_SEED"}
            spec = schema_cls.model_validate(raw)
            model_cls.objects.update_or_create(
                ref_key=spec.ref_key,
                defaults=spec.model_dump(exclude={"ref_key"}),
            )
            upserted += 1
    return upserted


def seed_static_reference_catalog(*, dry_run: bool = False) -> dict[str, Any]:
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

    fixtures_dir = _reference_fixtures_dir()
    # Legacy root fixtures (kept for backward compatibility / demo seeds)
    counts["numismatics"] += _upsert_json_array(
        fixtures_dir / "numismatics.json", NumismaticSpecSchema, StaticNumismaticSpec
    )
    counts["banknotes"] += _upsert_json_array(
        fixtures_dir / "banknotes.json", BanknoteSpecSchema, StaticBanknoteSpec
    )
    counts["cards"] += _upsert_json_array(
        fixtures_dir / "trading_cards.json", CardSpecSchema, StaticCardSpec
    )
    counts["grading"] += _upsert_json_array(
        fixtures_dir / "grading_reference.json",
        GradingReferenceSchema,
        StaticGradingReference,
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
        n = _upsert_json_array(path, schema_cls, model_cls)
        counts[count_key] = counts.get(count_key, 0) + n
        counts["packs_loaded"] += 1
        domain = str(pack.get("domain") or "unknown")
        domain_counts[domain] = domain_counts.get(domain, 0) + n

    int_counts = {k: int(v) for k, v in counts.items()}
    total_upserted = sum(v for k, v in int_counts.items() if k != "packs_loaded")
    ReferenceSyncLog.objects.create(
        sync_tier=ReferenceSyncLog.SyncTier.SEED,
        source_name="JSON_FIXTURES_AND_PACKS",
        status=ReferenceSyncLog.Status.SUCCESS,
        records_upserted=total_upserted,
        error_message=json.dumps({"domains": domain_counts, "packs_loaded": int_counts["packs_loaded"]}),
        completed_at=timezone.now(),
    )
    try:
        from apps.catalog.collection_completeness import seed_core_collection_packs

        seed_core_collection_packs()
    except Exception as exc:
        logger.warning("Collection pack seed after static seed skipped: %s", exc)
    try:
        cmc_updated = _sync_coin_master_catalog_to_specs()
        counts["numismatics_survival_synced"] = cmc_updated
    except Exception as exc:
        logger.warning("Coin master catalog survival sync skipped: %s", exc)
    return {**int_counts, "numismatics_survival_synced": counts.get("numismatics_survival_synced", 0), "domains": domain_counts}


def _sync_coin_master_catalog_to_specs() -> int:
    """Sync compiled coin_master_catalog.json mintages + survival estimates onto StaticNumismaticSpec."""
    cmc_path = _reference_fixtures_dir() / "compiled" / "chunks" / "coin_master_catalog.json"
    if not cmc_path.exists():
        return 0
    rows = json.loads(cmc_path.read_text(encoding="utf-8"))
    if not isinstance(rows, list):
        return 0

    def _norm(s: str) -> str:
        return "".join(ch for ch in (s or "").lower() if ch.isalnum())

    by_rk: dict[str, dict[str, Any]] = {}
    by_sym: dict[tuple[str, int, str], dict[str, Any]] = {}
    for r in rows:
        rk = str(r.get("ref_key") or "").strip()
        if rk:
            by_rk[rk] = r
        yr = r.get("year")
        ser = _norm(str(r.get("series_name") or ""))
        mm = str(r.get("mint_mark") or "").strip().upper()
        if mm in ("PLAIN", "NONE"):
            mm = ""
        if ser and yr:
            try:
                by_sym[(ser, int(yr), mm)] = r
                if mm == "P":
                    by_sym.setdefault((ser, int(yr), ""), r)
            except (TypeError, ValueError):
                continue

    updated = 0
    to_update: list[StaticNumismaticSpec] = []
    for spec in StaticNumismaticSpec.objects.filter(country__iexact="United States").iterator(chunk_size=500):
        row = by_rk.get(spec.ref_key)
        if row is None and spec.year_start:
            ser_n = _norm(spec.series or "")
            mints = spec.valid_mint_marks or [""]
            mm = str(mints[0] or "").strip().upper()
            row = by_sym.get((ser_n, int(spec.year_start), mm)) or by_sym.get((ser_n, int(spec.year_start), ""))
        if not row:
            continue
        changed = False
        om = row.get("original_mintage")
        if om and int(om) > 0 and not spec.mintage:
            spec.mintage = int(om)
            changed = True
        st = row.get("survival_estimate_total")
        if st and int(st) > 0 and not spec.survival_estimate_total:
            spec.survival_estimate_total = int(st)
            changed = True
        sm = row.get("survival_estimate_ms")
        if sm and int(sm) > 0 and not spec.survival_estimate_ms65:
            spec.survival_estimate_ms65 = int(sm)
            changed = True
        tier = str(row.get("key_date_tier") or "").upper()
        if tier in ("KEY", "KEY_DATE") and not spec.is_key_date:
            spec.is_key_date = True
            changed = True
        if changed:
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

def get_reference_coverage_status() -> dict[str, Any]:
    """Report per-domain row counts, completeness tier, and last sync provenance."""
    from django.db.models import Q

    num_total = StaticNumismaticSpec.objects.count()
    variety_n = StaticNumismaticSpec.objects.filter(item_kind="VARIETY").count()
    bullion_n = StaticNumismaticSpec.objects.filter(
        Q(item_kind="BULLION") | Q(item_kind="VINTAGE_BAR") | Q(series__icontains="Silver Eagle")
    ).count()
    # US circulating-ish coins: exclude pure variety-only if needed; use country US + COIN
    us_coins_n = StaticNumismaticSpec.objects.filter(
        country__icontains="United States", item_kind="COIN"
    ).count()

    bank_total = StaticBanknoteSpec.objects.count()
    star_n = StaticBanknoteSpec.objects.filter(record_kind="STAR_RUN").count()
    gb_n = StaticBanknoteSpec.objects.filter(record_kind="GOLDBACK").count()
    banknote_n = StaticBanknoteSpec.objects.filter(record_kind="BANKNOTE").count()
    cards_n = StaticCardSpec.objects.count()
    grading_n = StaticGradingReference.objects.count()

    from apps.catalog.collection_models import CollectionPack

    collection_packs_n = CollectionPack.objects.count()

    measured = {
        "us_coins": us_coins_n,
        "varieties": variety_n,
        "bullion": bullion_n,
        "banknotes": banknote_n,
        "star_runs": star_n,
        "goldbacks": gb_n,
        "cards": cards_n,
        "grading": grading_n,
        "collection_packs": collection_packs_n,
    }

    last_sync = ReferenceSyncLog.objects.order_by("-started_at").first()
    domains: dict[str, Any] = {}
    incomplete: list[str] = []
    for domain, meta in COVERAGE_THRESHOLDS.items():
        count = int(measured.get(domain, 0))
        min_rows = int(meta["min_rows"])
        complete = count >= min_rows
        if not complete:
            incomplete.append(domain)
        domains[domain] = {
            "tier": meta["tier"],
            "count": count,
            "min_rows": min_rows,
            "complete": complete,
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

    # Pokémon TCG (paginated), isolated per set
    for set_id in FLAGSHIP_POKEMON_SET_IDS:
        try:
            page = 1
            while page <= 20:
                url = f"https://api.pokemontcg.io/v2/cards?q=set.id:{set_id}&page={page}&pageSize=250"
                payload = _fetch_sync_json(http_client, url)
                data = payload.get("data", []) if isinstance(payload, dict) else []
                if not data:
                    break
                with transaction.atomic():
                    for card in data:
                        number = str(card.get("number") or "").strip()
                        name = str(card.get("name") or "").strip()
                        if not number or not name:
                            continue
                        set_obj = card.get("set") or {}
                        set_name = str(set_obj.get("name") or set_id)
                        code = str(set_obj.get("ptcgoCode") or set_id).upper()
                        ref_key = f"pokemon_{set_id}_{number}".lower().replace(" ", "_")[:120]
                        StaticCardSpec.objects.update_or_create(
                            ref_key=ref_key,
                            defaults={
                                "card_game": "Pokémon",
                                "set_name": set_name,
                                "set_code": code or set_id.upper(),
                                "card_number": number,
                                "card_name": name[:200],
                                "rarity": str(card.get("rarity") or "")[:64],
                                "artist": str(card.get("artist") or "")[:120],
                                "release_year": int(str(set_obj.get("releaseDate", "1999"))[:4])
                                if set_obj.get("releaseDate")
                                else 1999,
                                "sync_tier": "WEEKLY",
                                "source_name": "POKEMON_TCG_PUBLIC",
                                "external_ids": {"pokemon_tcg_id": card.get("id"), "set_id": set_id},
                                "extra_specs": {"flagship_checklist": True, "no_price_grid": True},
                                "keywords": [name.upper(), number, code, set_name.upper()],
                            },
                        )
                        upserted += 1
                total_count = int((payload.get("totalCount") or 0) if isinstance(payload, dict) else 0)
                if page * 250 >= total_count or len(data) < 250:
                    break
                page += 1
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
            # Include 500: pokemontcg.io intermittently returns Internal Server Error.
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
        seed_counts = seed_static_reference_catalog()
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

            # 2. Pokémon TCG Sets
            try:
                payload = _fetch_sync_json(http_client, "https://api.pokemontcg.io/v2/sets")
                data = payload.get("data", []) if isinstance(payload, dict) else []
                with transaction.atomic():
                    for s in data:
                        sid = str(s.get("id") or "").lower()
                        name = str(s.get("name") or "")
                        if sid and name:
                            ref_key = f"pokemon_set_{sid}"
                            StaticCardSpec.objects.update_or_create(
                                ref_key=ref_key,
                                defaults={
                                    "card_game": "Pokémon",
                                    "set_name": name,
                                    "set_code": str(s.get("ptcgoCode") or sid).upper(),
                                    "card_number": "SET_INDEX",
                                    "card_name": f"{name} Set Index",
                                    "release_year": int(str(s.get("releaseDate", "2000"))[:4]) if s.get("releaseDate") else None,
                                    "sync_tier": "WEEKLY",
                                    "source_name": "POKEMON_TCG_PUBLIC",
                                    "external_ids": {"pokemon_tcg_set_id": sid},
                                },
                            )
                            total_upserted += 1
            except Exception as exc:
                logger.warning("Pokemon TCG sets sync skipped: %s", exc)
                errors.append(f"PokemonTCG: {exc}")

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
