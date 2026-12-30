"""Daily internet pricing sync adapters and curated seed-pack loader for LocalPriceEntry."""

from __future__ import annotations

import json
import logging
import os
import re
import time
from datetime import date, timedelta
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Any

import httpx
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone

from apps.catalog.models import CollectionItem, ReferenceSyncLog, StaticCardSpec, StaticNumismaticSpec
from apps.valuation.local_pricing import (
    build_canonical_pricing_keys,
    bump_local_pricing_cache_version,
    normalize_grade_bucket,
)
from apps.valuation.models import LocalPriceEntry, LocalPriceHistory, SpotPriceSnapshot

logger = logging.getLogger(__name__)

_CENT = Decimal("0.01")
_PRICING_PACKS_DIR = (
    Path(__file__).resolve().parent.parent / "catalog" / "fixtures" / "reference" / "pricing"
)

STAKTRAKR_BASE_URL = "https://api.staktrakr.com/data/v2"
TCGCSV_BASE_URL = "https://tcgcsv.com/tcgplayer"
SCRYFALL_BULK_URL = "https://api.scryfall.com/bulk-data"
NUMISTA_V3_BASE_URL = "https://api.numista.com/v3"

_TCGCSV_CATEGORIES: tuple[tuple[int, str], ...] = (
    (3, "pokemon"),
    (1, "mtg"),
    (2, "yugioh"),
    (71, "lorcana"),
    (68, "onepiece"),
    (79, "starwars"),
)

_STAKTRAKR_SLUG_MAP: dict[str, tuple[str, str, Decimal]] = {
    "ase": ("bullion:ag:ase:1ozt", "SILVER", Decimal("0.999000")),
    "age": ("bullion:au:age:1ozt", "GOLD", Decimal("1.000000")),
    "buffalo": ("bullion:au:buffalo:1ozt", "GOLD", Decimal("0.999900")),
    "maple": ("bullion:ag:maple:1ozt", "SILVER", Decimal("0.999900")),
    "silver-maple": ("bullion:ag:maple:1ozt", "SILVER", Decimal("0.999900")),
    "gold-maple": ("bullion:au:maple:1ozt", "GOLD", Decimal("0.999900")),
    "britannia": ("bullion:ag:britannia:1ozt", "SILVER", Decimal("0.999000")),
    "krugerrand": ("bullion:ag:krugerrand:1ozt", "SILVER", Decimal("0.999000")),
    "libertad": ("bullion:ag:libertad:1ozt", "SILVER", Decimal("0.999000")),
    "philharmonic": ("bullion:ag:philharmonic:1ozt", "SILVER", Decimal("0.999000")),
    "generic-silver-round": ("bullion:ag:generic_round:1ozt", "SILVER", Decimal("0.999000")),
    "generic-silver-bar": ("bullion:ag:generic_bar:1ozt", "SILVER", Decimal("0.999000")),
    "copper-round": ("bullion:cu:generic_round:1oz_avdp", "COPPER", Decimal("0.910547")),
}

_GOLDBACK_DENOM_FACTORS: tuple[tuple[str, Decimal], ...] = (
    ("0.25", Decimal("0.25")),
    ("0.5", Decimal("0.50")),
    ("1", Decimal("1")),
    ("2", Decimal("2")),
    ("5", Decimal("5")),
    ("10", Decimal("10")),
    ("25", Decimal("25")),
    ("50", Decimal("50")),
    ("100", Decimal("100")),
)

_NUMISTA_GRADE_MAP: dict[str, str] = {
    "G": "AG_G",
    "VG": "VG_F",
    "F": "VG_F",
    "VF": "VF",
    "XF": "XF",
    "EF": "XF",
    "AU": "AU",
    "UNC": "MS63_64",
    "FDC": "MS67_68",
    "PROOF": "PR_PF",
}


def _max_sync_bytes() -> int:
    return int(getattr(settings, "LOCAL_PRICING_MAX_SYNC_BYTES", 25 * 1024 * 1024))


def _numista_daily_budget() -> int:
    return int(getattr(settings, "LOCAL_PRICING_NUMISTA_DAILY_BUDGET", 50))


def _grounded_daily_cap() -> int:
    return int(getattr(settings, "LOCAL_PRICING_GROUNDED_DAILY_CAP", 20))


def _to_dec(raw: Any, default: Decimal = Decimal("0.00")) -> Decimal:
    if raw is None or raw == "":
        return default
    try:
        d = Decimal(str(raw))
        return d if d.is_finite() else default
    except Exception:
        return default


def _q2(val: Decimal) -> Decimal:
    return val.quantize(_CENT, rounding=ROUND_HALF_UP)


def _slugify(val: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", (val or "").strip().lower()).strip("_") or "unknown"


def _fetch_stream_bytes(
    client: httpx.Client,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    max_bytes: int | None = None,
    etag_cache_key: str | None = None,
    max_retries: int = 2,
) -> bytes | None:
    """Fetch URL with bounded retries, conditional ETag/If-Modified-Since, and streaming byte cap.

    Returns None when HTTP 304 Not Modified is returned.
    """
    cap = max_bytes if max_bytes is not None else _max_sync_bytes()
    req_headers = dict(headers or {})
    if etag_cache_key:
        try:
            cached_meta = cache.get(etag_cache_key)
            if isinstance(cached_meta, dict):
                if cached_meta.get("etag"):
                    req_headers.setdefault("If-None-Match", str(cached_meta["etag"]))
                if cached_meta.get("last_modified"):
                    req_headers.setdefault("If-Modified-Since", str(cached_meta["last_modified"]))
        except Exception as exc:
            logger.debug("ETag cache read skipped: %s", exc)

    last_exc: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            with client.stream("GET", url, headers=req_headers) as resp:
                if resp.status_code == 304:
                    return None
                if resp.status_code in {429, 500, 502, 503, 504} and attempt < max_retries:
                    time.sleep(0.25 * (2**attempt))
                    continue
                resp.raise_for_status()
                content_len = resp.headers.get("content-length")
                if content_len and int(content_len) > cap:
                    raise ValueError(f"Response content-length {content_len} exceeds cap {cap} bytes.")
                buf = bytearray()
                for chunk in resp.iter_bytes(chunk_size=65536):
                    if not chunk:
                        continue
                    buf.extend(chunk)
                    if len(buf) > cap:
                        raise ValueError(f"Streamed response exceeded {cap} byte cap for {url}")
                if etag_cache_key:
                    meta = {
                        "etag": resp.headers.get("etag") or "",
                        "last_modified": resp.headers.get("last-modified") or "",
                    }
                    if meta["etag"] or meta["last_modified"]:
                        try:
                            cache.set(etag_cache_key, meta, timeout=60 * 60 * 48)
                        except Exception as exc:
                            logger.debug("ETag cache write skipped: %s", exc)
                return bytes(buf)
        except httpx.TransportError as exc:
            last_exc = exc
            if attempt < max_retries:
                time.sleep(0.25 * (2**attempt))
                continue
            raise
        except httpx.HTTPStatusError:
            raise
    if last_exc is not None:
        raise last_exc
    return b""


def _fetch_json(
    client: httpx.Client,
    url: str,
    *,
    headers: dict[str, str] | None = None,
    max_bytes: int | None = None,
    etag_cache_key: str | None = None,
) -> Any:
    raw = _fetch_stream_bytes(
        client,
        url,
        headers=headers,
        max_bytes=max_bytes,
        etag_cache_key=etag_cache_key,
    )
    if raw is None:
        return None
    return json.loads(raw.decode("utf-8"))


def _validate_entry_dict(row: dict[str, Any]) -> dict[str, Any]:
    required = ("asset_class", "canonical_key", "source_name", "pricing_basis")
    for k in required:
        if not str(row.get(k) or "").strip():
            raise ValueError(f"Pricing row missing required field {k!r}")

    basis = str(row["pricing_basis"]).upper()
    if basis not in LocalPriceEntry.PricingBasis.values:
        raise ValueError(f"Invalid pricing_basis: {basis!r}")
    asset_class = str(row["asset_class"]).upper()
    if asset_class not in LocalPriceEntry.AssetClass.values:
        raise ValueError(f"Invalid asset_class: {asset_class!r}")

    low = _q2(_to_dec(row.get("low_usd")))
    mid = _q2(_to_dec(row.get("mid_usd")))
    high = _q2(_to_dec(row.get("high_usd")))
    if basis in {LocalPriceEntry.PricingBasis.FIXED_USD, LocalPriceEntry.PricingBasis.FACE_VALUE}:
        if mid <= Decimal("0") and _to_dec(row.get("face_value_usd")) <= Decimal("0"):
            raise ValueError(f"Fixed/face pricing row {row['canonical_key']} requires positive mid_usd")
        if low <= Decimal("0"):
            low = mid
        if high < mid:
            high = mid
        if low > mid:
            low = mid

    return {
        "asset_class": asset_class,
        "canonical_key": str(row["canonical_key"]).strip()[:180],
        "grading_tier": str(row.get("grading_tier") or "RAW").upper(),
        "grade_bucket": str(row.get("grade_bucket") or "ANY").upper(),
        "finish_or_designation": str(row.get("finish_or_designation") or "").strip()[:48],
        "source_name": str(row["source_name"]).strip()[:48],
        "source_priority": int(row.get("source_priority") or 50),
        "pricing_basis": basis,
        "metal_type": str(row.get("metal_type") or "NONE").upper(),
        "fine_troy_oz": _to_dec(row.get("fine_troy_oz")).quantize(Decimal("0.000001")),
        "low_usd": low,
        "mid_usd": mid,
        "high_usd": high,
        "spot_multiplier": (
            _to_dec(row["spot_multiplier"]).quantize(Decimal("0.0001"))
            if row.get("spot_multiplier") is not None
            else None
        ),
        "premium_pct": (
            _to_dec(row["premium_pct"]).quantize(Decimal("0.0001"))
            if row.get("premium_pct") is not None
            else None
        ),
        "premium_usd": (
            _q2(_to_dec(row["premium_usd"]))
            if row.get("premium_usd") is not None
            else None
        ),
        "face_value_usd": (
            _q2(_to_dec(row["face_value_usd"]))
            if row.get("face_value_usd") is not None
            else None
        ),
        "sample_count": max(1, int(row.get("sample_count") or 1)),
        "raw_meta": row.get("raw_meta") if isinstance(row.get("raw_meta"), dict) else {},
        "expires_at": row.get("expires_at"),
    }


def _upsert_price_entries(
    rows: list[dict[str, Any]],
    *,
    as_of_date: date,
    dry_run: bool = False,
) -> int:
    validated = [_validate_entry_dict(r) for r in rows]
    if dry_run or not validated:
        return len(validated)

    count = 0
    chunk_size = 200
    for i in range(0, len(validated), chunk_size):
        chunk = validated[i : i + chunk_size]
        with transaction.atomic():
            for item in chunk:
                LocalPriceEntry.objects.update_or_create(
                    canonical_key=item["canonical_key"],
                    grading_tier=item["grading_tier"],
                    grade_bucket=item["grade_bucket"],
                    finish_or_designation=item["finish_or_designation"],
                    source_name=item["source_name"],
                    defaults={
                        "asset_class": item["asset_class"],
                        "source_priority": item["source_priority"],
                        "pricing_basis": item["pricing_basis"],
                        "metal_type": item["metal_type"],
                        "fine_troy_oz": item["fine_troy_oz"],
                        "low_usd": item["low_usd"],
                        "mid_usd": item["mid_usd"],
                        "high_usd": item["high_usd"],
                        "spot_multiplier": item["spot_multiplier"],
                        "premium_pct": item["premium_pct"],
                        "premium_usd": item["premium_usd"],
                        "face_value_usd": item["face_value_usd"],
                        "sample_count": item["sample_count"],
                        "as_of_date": as_of_date,
                        "expires_at": item["expires_at"],
                        "is_active": True,
                        "raw_meta": item["raw_meta"],
                    },
                )
                LocalPriceHistory.objects.update_or_create(
                    canonical_key=item["canonical_key"],
                    grading_tier=item["grading_tier"],
                    grade_bucket=item["grade_bucket"],
                    finish_or_designation=item["finish_or_designation"],
                    source_name=item["source_name"],
                    as_of_date=as_of_date,
                    defaults={
                        "pricing_basis": item["pricing_basis"],
                        "low_usd": item["low_usd"],
                        "mid_usd": item["mid_usd"],
                        "high_usd": item["high_usd"],
                    },
                )
                count += 1
    return count


class PricingSyncAdapter:
    """Base adapter for daily local pricing sync feeds."""

    name: str = "base"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        raise NotImplementedError


class CuratedPacksAdapter(PricingSyncAdapter):
    """Offline-safe loader for curated baseline curves & face-value guardrails."""

    name = "curated_packs"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        del client
        today = as_of_date or timezone.now().date()
        manifest_path = _PRICING_PACKS_DIR / "manifest.json"
        if not manifest_path.exists():
            return {"source": self.name, "upserted": 0, "status": "SKIPPED", "error": "manifest missing"}

        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        packs = manifest.get("packs") if isinstance(manifest, dict) else None
        if not isinstance(packs, list):
            raise ValueError("Invalid pricing packs manifest.json: 'packs' must be a list")

        all_rows: list[dict[str, Any]] = []
        for entry in packs:
            rel = str(entry.get("file") or "").strip()
            if not rel:
                continue
            pack_path = (_PRICING_PACKS_DIR / rel).resolve()
            if _PRICING_PACKS_DIR.resolve() not in pack_path.parents:
                raise ValueError(f"Pack path escapes pricing directory: {rel}")
            data = json.loads(pack_path.read_text(encoding="utf-8"))
            if not isinstance(data, list):
                raise ValueError(f"Pricing pack {rel} must be a JSON array")
            all_rows.extend(data)

        upserted = _upsert_price_entries(all_rows, as_of_date=today, dry_run=dry_run)
        return {"source": self.name, "upserted": upserted, "status": "SUCCESS"}


class StakTrakrAdapter(PricingSyncAdapter):
    """Keyless daily sync from StakTrakr v2 for Goldback rates, bullion retail premiums, and spot."""

    name = "staktrakr"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        today = as_of_date or timezone.now().date()
        http_client = client or httpx.Client(timeout=15.0, follow_redirects=True)
        close_client = client is None
        rows: list[dict[str, Any]] = []
        errors: list[str] = []

        try:
            # 1. Live spot cross-check (gives exact spot denominator for premium % computation)
            spots: dict[str, Decimal] = {}
            for mt in ("GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"):
                snap = SpotPriceSnapshot.objects.filter(metal_type=mt).first()
                if snap and snap.price_usd_per_troy_oz > 0:
                    spots[mt] = snap.price_usd_per_troy_oz

            try:
                spot_payload = _fetch_json(
                    http_client,
                    f"{STAKTRAKR_BASE_URL}/spot/latest.json",
                    etag_cache_key="pricing:etag:staktrakr:spot",
                )
                spot_data = spot_payload.get("data", spot_payload) if isinstance(spot_payload, dict) else {}
                if isinstance(spot_data, dict):
                    for sym, mt in (("xau", "GOLD"), ("xag", "SILVER"), ("xpt", "PLATINUM"), ("xpd", "PALLADIUM")):
                        node = spot_data.get(sym) or spot_data.get(sym.upper())
                        val = _to_dec(node.get("price") if isinstance(node, dict) else node)
                        if val > 0:
                            spots[mt] = val
            except Exception as exc:
                logger.debug("StakTrakr spot fetch skipped: %s", exc)

            # 2. Goldback official daily exchange rate
            try:
                gb_payload = _fetch_json(
                    http_client,
                    f"{STAKTRAKR_BASE_URL}/goldback/latest.json",
                    etag_cache_key="pricing:etag:staktrakr:goldback",
                )
                gb_data = gb_payload.get("data", gb_payload) if isinstance(gb_payload, dict) else {}
                if isinstance(gb_data, dict):
                    g1_rate = _to_dec(
                        gb_data.get("g1")
                        or gb_data.get("rate")
                        or gb_data.get("1")
                        or (gb_data.get("denominations") or {}).get("1")
                    )
                    if g1_rate > 0:
                        gold_spot = spots.get("GOLD", Decimal("0"))
                        mult = (g1_rate / (gold_spot * Decimal("0.001"))).quantize(Decimal("0.0001")) if gold_spot > 0 else None
                        for denom_tok, factor in _GOLDBACK_DENOM_FACTORS:
                            mid = _q2(g1_rate * factor)
                            low = _q2(mid * Decimal("0.96"))
                            high = _q2(mid * Decimal("1.04"))
                            rows.append(
                                {
                                    "asset_class": LocalPriceEntry.AssetClass.GOLDBACK,
                                    "canonical_key": f"goldback:{denom_tok}",
                                    "grading_tier": "RAW",
                                    "grade_bucket": "ANY",
                                    "source_name": "STAKTRAKR_V2",
                                    "source_priority": 20,
                                    "pricing_basis": LocalPriceEntry.PricingBasis.FIXED_USD,
                                    "metal_type": "GOLD",
                                    "fine_troy_oz": (Decimal("0.001000") * factor).quantize(Decimal("0.000001")),
                                    "low_usd": low,
                                    "mid_usd": mid,
                                    "high_usd": high,
                                    "spot_multiplier": mult,
                                    "raw_meta": {"g1_rate_usd": str(g1_rate)},
                                }
                            )
            except Exception as exc:
                errors.append(f"goldback: {exc}")

            # 3. Bullion dealer retail prices
            try:
                retail_payload = _fetch_json(
                    http_client,
                    f"{STAKTRAKR_BASE_URL}/retail/latest.json",
                    etag_cache_key="pricing:etag:staktrakr:retail",
                )
                retail_data = retail_payload.get("data", retail_payload) if isinstance(retail_payload, dict) else {}
                items_iter: list[tuple[str, dict[str, Any]]] = []
                if isinstance(retail_data, dict):
                    if isinstance(retail_data.get("coins"), dict):
                        items_iter = [(k, v) for k, v in retail_data["coins"].items() if isinstance(v, dict)]
                    else:
                        items_iter = [(k, v) for k, v in retail_data.items() if isinstance(v, dict)]
                elif isinstance(retail_data, list):
                    for node in retail_data:
                        if isinstance(node, dict) and node.get("slug"):
                            items_iter.append((str(node["slug"]), node))

                for slug, node in items_iter:
                    mapped = _STAKTRAKR_SLUG_MAP.get(slug.lower())
                    if not mapped:
                        continue
                    canon_key, metal, fine_oz = mapped
                    med = _to_dec(node.get("median") or node.get("mid") or node.get("price"))
                    lo = _to_dec(node.get("low"), default=med)
                    hi = _to_dec(node.get("high"), default=med)
                    if med <= 0:
                        continue
                    spot = spots.get(metal, Decimal("0"))
                    if metal == "COPPER" or spot <= 0:
                        rows.append(
                            {
                                "asset_class": LocalPriceEntry.AssetClass.BULLION,
                                "canonical_key": canon_key,
                                "grading_tier": "RAW",
                                "grade_bucket": "ANY",
                                "source_name": "STAKTRAKR_V2",
                                "source_priority": 20,
                                "pricing_basis": LocalPriceEntry.PricingBasis.FIXED_USD,
                                "metal_type": metal,
                                "fine_troy_oz": fine_oz,
                                "low_usd": _q2(lo),
                                "mid_usd": _q2(med),
                                "high_usd": _q2(hi),
                                "sample_count": int(node.get("vendor_count") or node.get("count") or 1),
                            }
                        )
                    else:
                        melt = spot * fine_oz
                        prem_pct = (((med - melt) / melt) * Decimal("100")).quantize(Decimal("0.0001")) if melt > 0 else Decimal("0")
                        lo_pct = (((lo - melt) / melt) * Decimal("100")).quantize(Decimal("0.01")) if melt > 0 else Decimal("0")
                        hi_pct = (((hi - melt) / melt) * Decimal("100")).quantize(Decimal("0.01")) if melt > 0 else Decimal("0")
                        rows.append(
                            {
                                "asset_class": LocalPriceEntry.AssetClass.BULLION,
                                "canonical_key": canon_key,
                                "grading_tier": "RAW",
                                "grade_bucket": "ANY",
                                "source_name": "STAKTRAKR_V2",
                                "source_priority": 20,
                                "pricing_basis": LocalPriceEntry.PricingBasis.SPOT_PLUS_PREMIUM,
                                "metal_type": metal,
                                "fine_troy_oz": fine_oz,
                                "low_usd": _q2(lo),
                                "mid_usd": _q2(med),
                                "high_usd": _q2(hi),
                                "premium_pct": max(Decimal("0"), prem_pct),
                                "sample_count": int(node.get("vendor_count") or node.get("count") or 1),
                                "raw_meta": {
                                    "low_premium_pct": str(max(Decimal("0"), lo_pct)),
                                    "high_premium_pct": str(max(Decimal("0"), hi_pct)),
                                    "staktrakr_slug": slug,
                                },
                            }
                        )
            except Exception as exc:
                errors.append(f"retail: {exc}")
        finally:
            if close_client:
                http_client.close()

        upserted = _upsert_price_entries(rows, as_of_date=today, dry_run=dry_run)
        status = "SUCCESS" if not errors else ("PARTIAL" if upserted > 0 else "FAILED")
        return {"source": self.name, "upserted": upserted, "status": status, "errors": errors}


class TcgCsvAdapter(PricingSyncAdapter):
    """Keyless daily TCGplayer mirror sync from tcgcsv.com scoped to catalog & vault card sets."""

    name = "tcgcsv"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        today = as_of_date or timezone.now().date()
        # Collect target set names/codes from StaticCardSpec + active vault CollectionItems
        target_sets: set[str] = set()
        for sc in StaticCardSpec.objects.values_list("set_name", "set_code").iterator():
            for part in sc:
                if part:
                    target_sets.add(_slugify(part))
        for item in CollectionItem.objects.filter(category=CollectionItem.Category.CARD).exclude(
            status=CollectionItem.Status.SOLD
        ).only("series", "attributes").iterator():
            attrs = item.attributes if isinstance(item.attributes, dict) else {}
            for part in (item.series, attrs.get("set_name"), attrs.get("set_code")):
                if part:
                    target_sets.add(_slugify(str(part)))

        if not target_sets:
            return {"source": self.name, "upserted": 0, "status": "SUCCESS", "errors": []}

        http_client = client or httpx.Client(timeout=20.0, follow_redirects=True)
        close_client = client is None
        rows: list[dict[str, Any]] = []
        errors: list[str] = []

        try:
            for cat_id, game_slug in _TCGCSV_CATEGORIES:
                try:
                    groups_payload = _fetch_json(
                        http_client,
                        f"{TCGCSV_BASE_URL}/{cat_id}/groups",
                        etag_cache_key=f"pricing:etag:tcgcsv:{cat_id}:groups",
                    )
                    groups = groups_payload.get("results", []) if isinstance(groups_payload, dict) else []
                    for grp in groups:
                        if not isinstance(grp, dict):
                            continue
                        grp_id = grp.get("groupId")
                        grp_name = str(grp.get("name") or "")
                        grp_abbr = str(grp.get("abbreviation") or "")
                        if not grp_id:
                            continue
                        if _slugify(grp_name) not in target_sets and _slugify(grp_abbr) not in target_sets:
                            continue
                        set_slug = _slugify(grp_abbr or grp_name)
                        products_payload = _fetch_json(
                            http_client,
                            f"{TCGCSV_BASE_URL}/{cat_id}/{grp_id}/products",
                        )
                        prices_payload = _fetch_json(
                            http_client,
                            f"{TCGCSV_BASE_URL}/{cat_id}/{grp_id}/prices",
                        )
                        prod_map: dict[int, str] = {}
                        for p in (products_payload or {}).get("results", []):
                            if not isinstance(p, dict) or not p.get("productId"):
                                continue
                            card_num = ""
                            for ext in p.get("extendedData") or []:
                                if isinstance(ext, dict) and str(ext.get("name") or "").lower() == "number":
                                    card_num = str(ext.get("value") or "").split("/")[0].strip().lower()
                                    break
                            prod_map[int(p["productId"])] = card_num or _slugify(str(p.get("name") or ""))[:40]
                        for pr in (prices_payload or {}).get("results", []):
                            if not isinstance(pr, dict) or not pr.get("productId"):
                                continue
                            pid = int(pr["productId"])
                            card_num = prod_map.get(pid)
                            if not card_num:
                                continue
                            mkt = _to_dec(pr.get("marketPrice") or pr.get("midPrice"))
                            if mkt <= 0:
                                continue
                            low = _to_dec(pr.get("lowPrice"), default=mkt)
                            high = _to_dec(pr.get("highPrice"), default=mkt)
                            finish = str(pr.get("subTypeName") or "Normal").strip()[:48]
                            rows.append(
                                {
                                    "asset_class": LocalPriceEntry.AssetClass.CARD,
                                    "canonical_key": f"card:{game_slug}:{set_slug}:{card_num}",
                                    "grading_tier": "RAW",
                                    "grade_bucket": "RAW_NM",
                                    "finish_or_designation": finish,
                                    "source_name": "TCGCSV",
                                    "source_priority": 25,
                                    "pricing_basis": LocalPriceEntry.PricingBasis.FIXED_USD,
                                    "low_usd": _q2(low),
                                    "mid_usd": _q2(mkt),
                                    "high_usd": _q2(high),
                                    "raw_meta": {"tcgplayer_product_id": pid, "group_id": grp_id},
                                }
                            )
                except Exception as exc:
                    errors.append(f"cat_{cat_id}: {exc}")
        finally:
            if close_client:
                http_client.close()

        upserted = _upsert_price_entries(rows, as_of_date=today, dry_run=dry_run)
        status = "SUCCESS" if not errors else ("PARTIAL" if upserted > 0 else "FAILED")
        return {"source": self.name, "upserted": upserted, "status": status, "errors": errors}


class ScryfallAdapter(PricingSyncAdapter):
    """Keyless daily MTG bulk pricing sync from api.scryfall.com/bulk-data."""

    name = "scryfall"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        today = as_of_date or timezone.now().date()
        target_pairs: set[tuple[str, str]] = set()
        for sc in StaticCardSpec.objects.filter(card_game__icontains="magic").values_list(
            "set_code", "card_number"
        ).iterator():
            if sc[0] and sc[1]:
                target_pairs.add((sc[0].strip().lower(), sc[1].strip().lower()))
        for item in CollectionItem.objects.filter(category=CollectionItem.Category.CARD).exclude(
            status=CollectionItem.Status.SOLD
        ).only("attributes").iterator():
            attrs = item.attributes if isinstance(item.attributes, dict) else {}
            if "magic" in str(attrs.get("card_game") or "").lower() or "mtg" in str(attrs.get("card_game") or "").lower():
                sc_code = str(attrs.get("set_code") or "").strip().lower()
                c_num = str(attrs.get("card_number") or "").strip().lower()
                if sc_code and c_num:
                    target_pairs.add((sc_code, c_num))

        if not target_pairs:
            return {"source": self.name, "upserted": 0, "status": "SUCCESS", "errors": []}

        http_client = client or httpx.Client(timeout=30.0, follow_redirects=True)
        close_client = client is None
        rows: list[dict[str, Any]] = []
        errors: list[str] = []

        try:
            bulk_meta = _fetch_json(http_client, SCRYFALL_BULK_URL)
            entries = bulk_meta.get("data", []) if isinstance(bulk_meta, dict) else []
            download_uri = ""
            for btype in ("oracle_cards", "default_cards"):
                for entry in entries:
                    if isinstance(entry, dict) and entry.get("type") == btype and entry.get("download_uri"):
                        download_uri = str(entry["download_uri"])
                        break
                if download_uri:
                    break
            if not download_uri:
                raise ValueError("Scryfall bulk-data response missing download_uri")

            raw_bytes = _fetch_stream_bytes(
                http_client,
                download_uri,
                etag_cache_key="pricing:etag:scryfall:bulk",
            )
            if raw_bytes:
                cards = json.loads(raw_bytes.decode("utf-8"))
                if not isinstance(cards, list):
                    raise ValueError("Scryfall bulk payload must be a JSON array")
                for card in cards:
                    if not isinstance(card, dict):
                        continue
                    set_code = str(card.get("set") or "").strip().lower()
                    col_num = str(card.get("collector_number") or "").strip().lower()
                    if (set_code, col_num) not in target_pairs:
                        continue
                    prices = card.get("prices") if isinstance(card.get("prices"), dict) else {}
                    for price_field, finish_label in (
                        ("usd", "Normal"),
                        ("usd_foil", "Foil"),
                        ("usd_etched", "Etched"),
                    ):
                        val = _to_dec(prices.get(price_field))
                        if val <= 0:
                            continue
                        rows.append(
                            {
                                "asset_class": LocalPriceEntry.AssetClass.CARD,
                                "canonical_key": f"card:mtg:{_slugify(set_code)}:{col_num}",
                                "grading_tier": "RAW",
                                "grade_bucket": "RAW_NM",
                                "finish_or_designation": finish_label,
                                "source_name": "SCRYFALL",
                                "source_priority": 25,
                                "pricing_basis": LocalPriceEntry.PricingBasis.FIXED_USD,
                                "low_usd": _q2(val * Decimal("0.85")),
                                "mid_usd": _q2(val),
                                "high_usd": _q2(val * Decimal("1.15")),
                            }
                        )
        except Exception as exc:
            errors.append(str(exc))
        finally:
            if close_client:
                http_client.close()

        upserted = _upsert_price_entries(rows, as_of_date=today, dry_run=dry_run)
        status = "SUCCESS" if not errors else ("PARTIAL" if upserted > 0 else "FAILED")
        return {"source": self.name, "upserted": upserted, "status": status, "errors": errors}


class NumistaSyncAdapter(PricingSyncAdapter):
    """Quota-budgeted daily Numista v3 price sync using operator NUMISTA_SYNC_API_KEY only."""

    name = "numista"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        from apps.accounts.platform_settings import get_platform_setting

        today = as_of_date or timezone.now().date()
        api_key = str(
            get_platform_setting("NUMISTA_SYNC_API_KEY", "")
            or getattr(settings, "NUMISTA_SYNC_API_KEY", "")
            or os.getenv("NUMISTA_SYNC_API_KEY", "")
        ).strip()
        if not api_key:
            return {"source": self.name, "upserted": 0, "status": "SKIPPED", "errors": []}

        budget = _numista_daily_budget()
        budget_key = f"pricing:numista:budget:{today.isoformat()}"
        used = int(cache.get(budget_key) or 0)
        remaining_budget = max(0, budget - used)
        if remaining_budget == 0:
            return {"source": self.name, "upserted": 0, "status": "SKIPPED", "errors": ["Daily budget exhausted"]}

        # Prioritize active vault items with static catalog numista_id, then StaticNumismaticSpec rows
        targets: list[tuple[str, int, int | None, str, str, Decimal]] = []
        seen_keys: set[str] = set()
        for item in CollectionItem.objects.exclude(status=CollectionItem.Status.SOLD).only(
            "title", "series", "year", "mint_mark", "denomination", "country", "metal_type",
            "fine_troy_oz", "catalog_numbers", "category", "attributes", "grade", "estimated_grade", "grading_service",
        )[:200]:
            cats = item.catalog_numbers if isinstance(item.catalog_numbers, dict) else {}
            tid = cats.get("numista_type_id") or cats.get("numista")
            iid = cats.get("numista_issue_id")
            if not tid:
                continue
            try:
                type_id = int(str(tid).lstrip("N#"))
                issue_id = int(iid) if iid else None
            except ValueError:
                continue
            keys = build_canonical_pricing_keys(item)
            ckey = keys["primary_key"]
            if ckey in seen_keys:
                continue
            seen_keys.add(ckey)
            targets.append(
                (
                    ckey,
                    type_id,
                    issue_id,
                    keys["asset_class"],
                    str(item.metal_type or "NONE"),
                    Decimal(str(item.fine_troy_oz or 0)),
                )
            )

        for spec in StaticNumismaticSpec.objects.exclude(catalog_numbers={})[:200]:
            cats = spec.catalog_numbers if isinstance(spec.catalog_numbers, dict) else {}
            tid = cats.get("numista_type_id") or cats.get("numista")
            iid = cats.get("numista_issue_id")
            if not tid:
                continue
            try:
                type_id = int(str(tid).lstrip("N#"))
                issue_id = int(iid) if iid else None
            except ValueError:
                continue
            yr = str(spec.year_start or "nd")
            ckey = f"coin:{_slugify(spec.country)[:8]}:{_slugify(spec.series or spec.title)[:48]}:{yr}:none"
            if ckey in seen_keys:
                continue
            seen_keys.add(ckey)
            targets.append((ckey, type_id, issue_id, LocalPriceEntry.AssetClass.COIN, spec.metal_type, spec.fine_troy_oz))

        http_client = client or httpx.Client(timeout=15.0)
        close_client = client is None
        headers = {"Numista-API-Key": api_key, "Accept": "application/json"}
        rows: list[dict[str, Any]] = []
        errors: list[str] = []
        reqs = 0

        try:
            for ckey, type_id, issue_id, asset_cls, metal, fine_oz in targets:
                if reqs >= remaining_budget:
                    break
                try:
                    eff_issue_id = issue_id
                    if eff_issue_id is None:
                        if reqs >= remaining_budget:
                            break
                        reqs += 1
                        issues_data = _fetch_json(
                            http_client,
                            f"{NUMISTA_V3_BASE_URL}/types/{type_id}/issues",
                            headers=headers,
                        )
                        issues_list = issues_data if isinstance(issues_data, list) else (issues_data or {}).get("issues", [])
                        if issues_list and isinstance(issues_list[0], dict) and issues_list[0].get("id"):
                            eff_issue_id = int(issues_list[0]["id"])
                    if eff_issue_id is None or reqs >= remaining_budget:
                        continue
                    reqs += 1
                    price_data = _fetch_json(
                        http_client,
                        f"{NUMISTA_V3_BASE_URL}/types/{type_id}/issues/{eff_issue_id}/prices",
                        headers=headers,
                    )
                    currency = str((price_data or {}).get("currency") or "USD").upper()
                    price_list = (price_data or {}).get("prices", []) if isinstance(price_data, dict) else []
                    for p in price_list:
                        if not isinstance(p, dict):
                            continue
                        val = _to_dec(p.get("price"))
                        if val <= 0 or currency != "USD":
                            continue
                        grade_raw = str(p.get("grade") or "").upper()
                        bucket = _NUMISTA_GRADE_MAP.get(grade_raw) or normalize_grade_bucket(grade_raw)
                        rows.append(
                            {
                                "asset_class": asset_cls,
                                "canonical_key": ckey,
                                "grading_tier": "RAW",
                                "grade_bucket": bucket,
                                "source_name": "NUMISTA_V3",
                                "source_priority": 30,
                                "pricing_basis": LocalPriceEntry.PricingBasis.FIXED_USD,
                                "metal_type": metal,
                                "fine_troy_oz": fine_oz,
                                "low_usd": _q2(val * Decimal("0.85")),
                                "mid_usd": _q2(val),
                                "high_usd": _q2(val * Decimal("1.15")),
                                "raw_meta": {"numista_type_id": type_id, "numista_issue_id": eff_issue_id},
                            }
                        )
                except Exception as exc:
                    errors.append(f"type_{type_id}: {exc}")
        finally:
            if close_client:
                http_client.close()
            if reqs > 0:
                try:
                    cache.set(budget_key, used + reqs, timeout=60 * 60 * 36)
                except Exception as exc:
                    logger.debug("Numista budget cache write skipped: %s", exc)

        upserted = _upsert_price_entries(rows, as_of_date=today, dry_run=dry_run)
        status = "SUCCESS" if not errors else ("PARTIAL" if upserted > 0 else "FAILED")
        return {"source": self.name, "upserted": upserted, "requests_used": reqs, "status": status, "errors": errors}


class GroundedConsensusAdapter(PricingSyncAdapter):
    """Bounded daily Gemini Search Grounding consensus for unpriced canonical vault identities."""

    name = "grounded_consensus"

    def run(
        self,
        *,
        client: httpx.Client | None = None,
        as_of_date: date | None = None,
        dry_run: bool = False,
    ) -> dict[str, Any]:
        from apps.accounts.platform_vision import platform_gemini_api_key, platform_gemini_model
        from apps.vision.services import (
            _extract_gemini_grounded_sources,
            _extract_gemini_text,
            extract_grounding_market_comps,
        )

        today = as_of_date or timezone.now().date()
        api_key = platform_gemini_api_key()
        if not api_key:
            return {"source": self.name, "upserted": 0, "status": "SKIPPED", "errors": []}

        cap = _grounded_daily_cap()
        existing_keys = set(
            LocalPriceEntry.objects.filter(is_active=True).values_list("canonical_key", flat=True)
        )
        candidates: list[tuple[str, str, str, CollectionItem]] = []
        seen: set[str] = set()
        for item in CollectionItem.objects.exclude(status=CollectionItem.Status.SOLD).order_by("-created_at")[:250]:
            keys = build_canonical_pricing_keys(item)
            ckey = keys["primary_key"]
            if ckey in existing_keys or ckey in seen:
                continue
            seen.add(ckey)
            candidates.append((ckey, keys["grading_tier"], keys["grade_bucket"], item))
            if len(candidates) >= cap:
                break

        if not candidates:
            return {"source": self.name, "upserted": 0, "status": "SUCCESS", "errors": []}

        http_client = client or httpx.Client(timeout=20.0)
        close_client = client is None
        model_name = platform_gemini_model()
        url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent"
        rows: list[dict[str, Any]] = []
        errors: list[str] = []

        try:
            for ckey, tier, bucket, item in candidates:
                prompt = (
                    "Search current sold and retail market prices in USD for this exact collectible and "
                    "return JSON with low_usd, mid_usd, high_usd:\n"
                    f"Title: {item.title}\nYear: {item.year}\nGrading: {item.grading_service} {item.grade or item.estimated_grade}"
                )
                body = {
                    "contents": [{"parts": [{"text": prompt}]}],
                    "tools": [{"google_search": {}}],
                    "generationConfig": {"temperature": 0.1, "maxOutputTokens": 512},
                }
                try:
                    resp = http_client.post(url, json=body, headers={"x-goog-api-key": api_key})
                    resp.raise_for_status()
                    data = resp.json()
                    text_out = _extract_gemini_text(data)
                    sources = _extract_gemini_grounded_sources(data)
                    comps = extract_grounding_market_comps(sources, text_context=text_out)
                    if not comps or int(comps.get("count") or 0) < 2:
                        continue
                    med = _to_dec(comps.get("median") or comps.get("value"))
                    lo = _to_dec(comps.get("low"), default=med)
                    hi = _to_dec(comps.get("high"), default=med)
                    if med <= 0:
                        continue
                    rows.append(
                        {
                            "asset_class": build_canonical_pricing_keys(item)["asset_class"],
                            "canonical_key": ckey,
                            "grading_tier": tier,
                            "grade_bucket": bucket,
                            "source_name": "GROUNDED_CONSENSUS",
                            "source_priority": 45,
                            "pricing_basis": LocalPriceEntry.PricingBasis.FIXED_USD,
                            "metal_type": str(item.metal_type or "NONE"),
                            "fine_troy_oz": Decimal(str(item.fine_troy_oz or 0)),
                            "low_usd": _q2(lo),
                            "mid_usd": _q2(med),
                            "high_usd": _q2(hi),
                            "sample_count": int(comps.get("count") or 2),
                            "expires_at": timezone.now() + timedelta(days=14),
                            "raw_meta": {"grounded_citations": len(sources)},
                        }
                    )
                except Exception as exc:
                    errors.append(f"{ckey}: {exc}")
        finally:
            if close_client:
                http_client.close()

        upserted = _upsert_price_entries(rows, as_of_date=today, dry_run=dry_run)
        status = "SUCCESS" if not errors else ("PARTIAL" if upserted > 0 else "FAILED")
        return {"source": self.name, "upserted": upserted, "status": status, "errors": errors}


_ADAPTER_REGISTRY: dict[str, PricingSyncAdapter] = {
    "curated_packs": CuratedPacksAdapter(),
    "staktrakr": StakTrakrAdapter(),
    "tcgcsv": TcgCsvAdapter(),
    "scryfall": ScryfallAdapter(),
    "numista": NumistaSyncAdapter(),
    "grounded_consensus": GroundedConsensusAdapter(),
}


def run_daily_local_pricing_sync(
    *,
    sources: list[str] | None = None,
    offline: bool = False,
    dry_run: bool = False,
    client: httpx.Client | None = None,
) -> dict[str, Any]:
    """Execute daily local pricing sync across selected adapters with per-source ReferenceSyncLog isolation."""
    today = timezone.now().date()
    if offline:
        selected = ["curated_packs"]
    elif sources:
        selected = [s.strip().lower() for s in sources if s.strip().lower() in _ADAPTER_REGISTRY]
    else:
        selected = ["curated_packs", "staktrakr", "tcgcsv", "scryfall", "numista", "grounded_consensus"]

    total_upserted = 0
    results: dict[str, Any] = {}
    errors: list[str] = []

    for src_name in selected:
        adapter = _ADAPTER_REGISTRY[src_name]
        log = ReferenceSyncLog.objects.create(
            sync_tier=ReferenceSyncLog.SyncTier.PRICING,
            source_name=f"LOCAL_PRICING:{src_name.upper()}",
            status=ReferenceSyncLog.Status.RUNNING,
        )
        try:
            res = adapter.run(client=client, as_of_date=today, dry_run=dry_run)
            upserted = int(res.get("upserted") or 0)
            total_upserted += upserted
            src_errs = res.get("errors") or []
            if src_errs:
                errors.extend(f"{src_name}: {e}" for e in src_errs)
            raw_status = str(res.get("status") or "SUCCESS").upper()
            log.status = (
                ReferenceSyncLog.Status.PARTIAL
                if raw_status == "PARTIAL"
                else (ReferenceSyncLog.Status.FAILED if raw_status == "FAILED" else ReferenceSyncLog.Status.SUCCESS)
            )
            log.records_upserted = upserted
            log.error_message = "; ".join(str(e) for e in src_errs)[:1000]
            log.completed_at = timezone.now()
            log.save()
            results[src_name] = res
        except Exception as exc:
            logger.warning("Local pricing sync adapter %s failed: %s", src_name, exc)
            errors.append(f"{src_name}: {exc}")
            log.status = ReferenceSyncLog.Status.FAILED
            log.error_message = str(exc)[:1000]
            log.completed_at = timezone.now()
            log.save()
            results[src_name] = {"source": src_name, "upserted": 0, "status": "FAILED", "errors": [str(exc)]}

    if total_upserted > 0 and not dry_run:
        bump_local_pricing_cache_version()
        try:
            from apps.catalog.vault_uplift import bump_kb_revision

            bump_kb_revision()
        except Exception as exc:
            logger.debug("KB revision bump skipped: %s", exc)

    overall_status = (
        ReferenceSyncLog.Status.SUCCESS
        if not errors
        else (ReferenceSyncLog.Status.PARTIAL if total_upserted > 0 else ReferenceSyncLog.Status.FAILED)
    )
    return {
        "status": overall_status,
        "total_upserted": total_upserted,
        "sources": results,
        "errors": errors,
    }
