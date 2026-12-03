"""Live-spot Buy-Desk payout calculator (pure functions; no database access)."""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from apps.catalog.models import TROY_OZ_GRAMS, compute_fine_troy_oz
from apps.valuation.valuation_math import CONSTITUTIONAL_SILVER_FACTORS, constitutional_x_face

CENT = Decimal("0.01")
HUNDRED = Decimal("100")

SCRAP_GOLD = "SCRAP_GOLD"
STERLING = "STERLING"
JUNK_SILVER = "JUNK_SILVER"
BULLION = "BULLION"
SLAB = "SLAB"
LINE_KINDS = (SCRAP_GOLD, STERLING, JUNK_SILVER, BULLION, SLAB)

# Default dealer payout as a percentage of live spot melt (or of bid for slabs). All overridable
# per workspace (`DealerDeskSettings.payout_pcts`) and per line (`payout_pct`).
DEFAULT_PAYOUT_PCTS: dict[str, Decimal] = {
    "GOLD_10K": Decimal("75"),
    "GOLD_14K": Decimal("80"),
    "GOLD_18K": Decimal("85"),
    "GOLD_22K": Decimal("90"),
    "GOLD_24K": Decimal("95"),
    "STERLING": Decimal("75"),
    "JUNK_90": Decimal("90"),
    "JUNK_40": Decimal("85"),
    "JUNK_35": Decimal("85"),
    "BULLION_GOLD": Decimal("97"),
    "BULLION_SILVER": Decimal("92"),
    "BULLION_PLATINUM": Decimal("92"),
    "BULLION_PALLADIUM": Decimal("90"),
    "SLAB": Decimal("70"),
}

JUNK_SILVER_TYPES: dict[str, dict[str, Any]] = {
    "90": {"preset": "US_90_CIRC", "purity": Decimal("0.900"), "pct_key": "JUNK_90", "label": "90% Silver"},
    "40": {"preset": "US_40_KENNEDY", "purity": Decimal("0.400"), "pct_key": "JUNK_40", "label": "40% Silver"},
    "35": {
        "preset": "US_35_WAR_NICKEL",
        "purity": Decimal("0.350"),
        "pct_key": "JUNK_35",
        "label": "35% War Nickels",
    },
}
BULLION_METALS = ("GOLD", "SILVER", "PLATINUM", "PALLADIUM")
STERLING_PURITY = Decimal("0.925")


class BuyDeskError(ValueError):
    """Invalid or unpriceable Buy Ticket line (maps to HTTP 400)."""


@dataclass
class PricedLine:
    kind: str
    description: str
    payout: Decimal
    base_value: Decimal
    payout_pct: Decimal | None
    quantity: int = 1
    item_fields: dict[str, Any] = field(default_factory=dict)
    detail: dict[str, Any] = field(default_factory=dict)


def money(value: Decimal) -> Decimal:
    return Decimal(value).quantize(CENT, rounding=ROUND_HALF_UP)


def resolve_payout_pcts(overrides: dict[str, Any] | None) -> dict[str, Decimal]:
    merged = dict(DEFAULT_PAYOUT_PCTS)
    for key, raw in (overrides or {}).items():
        try:
            pct = Decimal(str(raw))
        except Exception:  # noqa: BLE001
            continue
        if Decimal("0") <= pct <= Decimal("200"):
            merged[str(key).upper()] = pct
    return merged


def _need_spot(spots: dict[str, Decimal], metal: str) -> Decimal:
    spot = spots.get(metal)
    if spot is None or spot <= 0:
        raise BuyDeskError(f"No live {metal.title()} spot price is available yet; try again shortly.")
    return Decimal(spot)


def _pct(line: dict[str, Any], pcts: dict[str, Decimal], key: str) -> Decimal:
    raw = line.get("payout_pct")
    if raw is None:
        return pcts[key]
    pct = Decimal(str(raw))
    if pct < 0 or pct > 200:
        raise BuyDeskError("payout_pct must be between 0 and 200.")
    return pct


def _dec(line: dict[str, Any], key: str, *, required: bool = True) -> Decimal | None:
    raw = line.get(key)
    if raw is None or raw == "":
        if required:
            raise BuyDeskError(f"'{key}' is required for {line.get('kind')} lines.")
        return None
    value = Decimal(str(raw))
    if value < 0:
        raise BuyDeskError(f"'{key}' must be >= 0.")
    return value


def price_line(
    line: dict[str, Any], spots: dict[str, Decimal], pcts: dict[str, Decimal]
) -> PricedLine:
    """Price one Buy Ticket line at live spot; returns payout plus the vault-item field template."""
    kind = str(line.get("kind") or "").upper()
    if kind not in LINE_KINDS:
        raise BuyDeskError(f"Unsupported line kind '{kind}'. Use one of: {', '.join(LINE_KINDS)}.")
    quantity = max(1, int(line.get("quantity") or 1))
    custom_title = str(line.get("title") or "").strip()

    if kind == SCRAP_GOLD:
        karat = int(line.get("karat") or 0)
        if not 1 <= karat <= 24:
            raise BuyDeskError("karat must be between 1 and 24.")
        grams = _dec(line, "weight_g")
        assert grams is not None
        purity = (Decimal(karat) / Decimal(24)).quantize(Decimal("0.000001"))
        fine_oz = compute_fine_troy_oz(grams, "G", purity, "GOLD")
        spot = _need_spot(spots, "GOLD")
        melt = money(fine_oz * spot)
        pct = _pct(line, pcts, f"GOLD_{karat}K" if f"GOLD_{karat}K" in pcts else "GOLD_14K")
        payout = money(melt * pct / HUNDRED)
        title = custom_title or f"{karat}k Gold Scrap ({grams.normalize():f} g)"
        return PricedLine(
            kind=kind,
            description=title,
            payout=payout,
            base_value=melt,
            payout_pct=pct,
            item_fields={
                "category": "OTHER",
                "title": title,
                "metal_type": "GOLD",
                "weight_value": grams,
                "weight_unit": "G",
                "purity": purity,
                "quantity": 1,
                "market_value_unit": melt,
            },
            detail={"karat": karat, "weight_g": str(grams), "fine_troy_oz": str(fine_oz), "spot": str(spot)},
        )

    if kind == STERLING:
        grams = _dec(line, "weight_g")
        assert grams is not None
        fine_oz = compute_fine_troy_oz(grams, "G", STERLING_PURITY, "SILVER")
        spot = _need_spot(spots, "SILVER")
        melt = money(fine_oz * spot)
        pct = _pct(line, pcts, "STERLING")
        payout = money(melt * pct / HUNDRED)
        title = custom_title or f"Sterling Silver .925 Scrap ({grams.normalize():f} g)"
        return PricedLine(
            kind=kind,
            description=title,
            payout=payout,
            base_value=melt,
            payout_pct=pct,
            item_fields={
                "category": "OTHER",
                "title": title,
                "metal_type": "SILVER",
                "weight_value": grams,
                "weight_unit": "G",
                "purity": STERLING_PURITY,
                "quantity": 1,
                "market_value_unit": melt,
            },
            detail={"weight_g": str(grams), "fine_troy_oz": str(fine_oz), "spot": str(spot)},
        )

    if kind == JUNK_SILVER:
        silver_type = str(line.get("silver_type") or "90")
        meta = JUNK_SILVER_TYPES.get(silver_type)
        if meta is None:
            raise BuyDeskError("silver_type must be one of 90, 40, or 35.")
        face = _dec(line, "face_value")
        assert face is not None
        factor = CONSTITUTIONAL_SILVER_FACTORS[meta["preset"]]
        fine_oz = (face * factor).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)
        spot = _need_spot(spots, "SILVER")
        melt_x_face = constitutional_x_face(spot, meta["preset"])
        melt = money(face * melt_x_face)
        x_face = _dec(line, "x_face", required=False)
        if x_face is not None and x_face > 0:
            payout = money(face * x_face)
            pct = money(payout / melt * HUNDRED) if melt > 0 else None
            detail_x = x_face
        else:
            pct = _pct(line, pcts, meta["pct_key"])
            payout = money(melt * pct / HUNDRED)
            detail_x = (payout / face).quantize(Decimal("0.0001")) if face > 0 else Decimal("0")
        title = custom_title or f"${face.normalize():f} Face {meta['label']} Junk Silver"
        purity = meta["purity"]
        gross_oz = (fine_oz / purity).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)
        return PricedLine(
            kind=kind,
            description=title,
            payout=payout,
            base_value=melt,
            payout_pct=pct,
            item_fields={
                "category": "COIN",
                "title": title,
                "country": "United States",
                "denomination": f"Junk Silver {silver_type}%",
                "metal_type": "SILVER",
                "weight_value": gross_oz,
                "weight_unit": "OZ_T",
                "purity": purity,
                "quantity": 1,
                "market_value_unit": melt,
            },
            detail={
                "silver_type": silver_type,
                "face_value": str(face),
                "fine_troy_oz": str(fine_oz),
                "melt_x_face": str(melt_x_face),
                "payout_x_face": str(detail_x),
                "spot": str(spot),
            },
        )

    if kind == BULLION:
        metal = str(line.get("metal_type") or "").upper()
        if metal not in BULLION_METALS:
            raise BuyDeskError(f"metal_type must be one of {', '.join(BULLION_METALS)}.")
        fine_unit = _dec(line, "fine_troy_oz", required=False)
        weight_value = _dec(line, "weight_value", required=False)
        weight_unit = str(line.get("weight_unit") or "OZ_T").upper()
        purity = _dec(line, "purity", required=False) or Decimal("0.999")
        if fine_unit is None or fine_unit <= 0:
            if weight_value is None or weight_value <= 0:
                raise BuyDeskError("Bullion lines need fine_troy_oz or weight_value (+ weight_unit/purity).")
            fine_unit = compute_fine_troy_oz(weight_value, weight_unit, purity, metal)
        else:
            weight_value = fine_unit
            weight_unit = "OZ_T"
            purity = Decimal("1.000000") if not line.get("purity") else purity
        spot = _need_spot(spots, metal)
        melt = money(fine_unit * spot * quantity)
        pct = _pct(line, pcts, f"BULLION_{metal}")
        payout = money(melt * pct / HUNDRED)
        category = str(line.get("category") or "BAR").upper()
        if category not in {"BAR", "ROUND", "COIN"}:
            category = "BAR"
        title = custom_title or f"{metal.title()} Bullion {fine_unit.normalize():f} ozt"
        return PricedLine(
            kind=kind,
            description=title,
            payout=payout,
            base_value=melt,
            payout_pct=pct,
            quantity=quantity,
            item_fields={
                "category": category,
                "title": title,
                "metal_type": metal,
                "weight_value": weight_value,
                "weight_unit": weight_unit,
                "purity": purity,
                "quantity": quantity,
                "market_value_unit": money(melt / quantity),
            },
            detail={"fine_troy_oz": str(fine_unit), "spot": str(spot), "quantity": quantity},
        )

    # SLAB
    bid = _dec(line, "bid_value")
    assert bid is not None
    total_bid = money(bid * quantity)
    pct = _pct(line, pcts, "SLAB")
    payout = money(total_bid * pct / HUNDRED)
    title = custom_title or " ".join(
        p
        for p in (
            str(line.get("year") or "").strip(),
            str(line.get("mint_mark") or "").strip(),
            str(line.get("series") or "").strip(),
            str(line.get("grade") or "").strip(),
        )
        if p
    ) or "Slabbed Coin"
    return PricedLine(
        kind=kind,
        description=title,
        payout=payout,
        base_value=total_bid,
        payout_pct=pct,
        quantity=quantity,
        item_fields={
            "category": "SLAB",
            "title": title,
            "series": str(line.get("series") or ""),
            "year": str(line.get("year") or ""),
            "mint_mark": str(line.get("mint_mark") or ""),
            "grade": str(line.get("grade") or ""),
            "grading_service": str(line.get("grading_service") or "NONE").upper(),
            "cert_number": str(line.get("cert_number") or "").strip(),
            "metal_type": "NONE",
            "quantity": quantity,
            "market_value_unit": money(bid),
        },
        detail={"bid_value": str(bid), "quantity": quantity},
    )


def grams_to_troy_oz(grams: Decimal) -> Decimal:
    return (grams / TROY_OZ_GRAMS).quantize(Decimal("0.000001"), rounding=ROUND_HALF_UP)


def price_ticket(
    lines: list[dict[str, Any]],
    spots: dict[str, Decimal],
    pcts: dict[str, Decimal],
    *,
    trade_in_offset: Decimal | str | int | float = 0,
) -> dict[str, Any]:
    """Price every line, then subtract the trade-in offset to derive the cash payout."""
    if not lines:
        raise BuyDeskError("A buy ticket needs at least one line.")
    if len(lines) > 100:
        raise BuyDeskError("A buy ticket supports at most 100 lines.")
    priced = [price_line(line, spots, pcts) for line in lines]
    subtotal = money(sum((p.payout for p in priced), Decimal("0")))
    offset = money(Decimal(str(trade_in_offset or 0)))
    if offset < 0:
        raise BuyDeskError("trade_in_offset must be >= 0.")
    if offset > subtotal:
        raise BuyDeskError("trade_in_offset cannot exceed the ticket subtotal.")
    return {
        "lines": priced,
        "subtotal": subtotal,
        "trade_in_offset": offset,
        "total_payout": money(subtotal - offset),
    }
