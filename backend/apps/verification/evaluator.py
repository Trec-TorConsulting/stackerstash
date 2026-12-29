"""Deterministic server-side evaluator for physical authentication checks."""

from __future__ import annotations

from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from typing import Any

from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.authentication import (
    get_authentication_profile,
    get_physical_profile_for_item,
    has_measured_acoustic_profile,
    has_sourced_reed_count,
)

DEFAULT_DIAMETER_TOL_MM = Decimal("0.15")
DEFAULT_THICKNESS_TOL_MM = Decimal("0.12")
DEFAULT_SG_TOL = Decimal("0.15")
DEFAULT_WEIGHT_TOL_PCT = Decimal("0.02")


def _to_dec(val: Any) -> Decimal | None:
    if val is None or val == "":
        return None
    try:
        return Decimal(str(val))
    except (InvalidOperation, ValueError, TypeError):
        return None


def compute_specific_gravity(
    dry_weight_g: Any,
    wet_weight_g: Any,
    sg_method: str = "TARED_WATER_CUP",
) -> Decimal | None:
    """Compute Specific Gravity using tared water cup or suspended under-balance mode.

    Raises ValueError on non-positive displacement or invalid method inputs.
    """
    dry = _to_dec(dry_weight_g)
    wet = _to_dec(wet_weight_g)
    if dry is None and wet is None:
        return None
    if dry is None or wet is None:
        raise ValueError("Both dry_weight_g and wet_weight_g are required to compute SG.")
    if dry <= 0:
        raise ValueError("dry_weight_g must be > 0.")

    method = (sg_method or "TARED_WATER_CUP").strip().upper()
    if method == "TARED_WATER_CUP":
        if wet <= 0:
            raise ValueError("Displaced water weight must be > 0 for TARED_WATER_CUP.")
        denom = wet
    elif method == "SUSPENDED_WEIGHT":
        denom = dry - wet
        if denom <= 0:
            raise ValueError("dry_weight_g must be greater than submerged wet_weight_g.")
    else:
        raise ValueError(f"Unsupported sg_method: {sg_method}")

    return (dry / denom).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)


def resolve_expected_specs(item: CollectionItem) -> dict[str, Any]:
    """Build expected physical tolerances and counterfeit diagnostics for an item."""
    profile = get_physical_profile_for_item(
        title=item.title or "",
        series=item.series or "",
        year=item.year or None,
        metal_type=item.metal_type or "",
    )
    auth_info = get_authentication_profile(f"{item.year or ''} {item.series or ''} {item.title or ''}")
    title_upper = f"{item.year or ''} {item.series or ''} {item.title or ''}".upper()

    weight_g = _to_dec(profile["weight_g"]) if profile else _to_dec(item.gross_weight_grams)
    weight_tol = _to_dec(item.weight_tolerance_g)
    if weight_tol is None and profile:
        weight_tol = _to_dec(profile.get("weight_tolerance_g"))
    if weight_tol is None and weight_g is not None and weight_g > 0:
        weight_tol = (weight_g * DEFAULT_WEIGHT_TOL_PCT).quantize(Decimal("0.0001"), rounding=ROUND_HALF_UP)

    diameter_mm = _to_dec(profile["diameter_mm"]) if profile else _to_dec(item.diameter_mm)
    thickness_mm = _to_dec(profile["thickness_mm"]) if profile else _to_dec(item.thickness_mm)

    sg_target = _to_dec(item.specific_gravity_target) or (_to_dec(profile["sg_target"]) if profile else None)
    sg_tol = _to_dec(profile.get("sg_tolerance")) if profile else DEFAULT_SG_TOL
    if sg_tol is None:
        sg_tol = DEFAULT_SG_TOL

    acoustic_available = has_measured_acoustic_profile(profile)
    reed_available = has_sourced_reed_count(profile)

    ping_f1 = _to_dec(profile["f1_hz"]) if acoustic_available and profile else None
    ping_f2 = _to_dec(profile["f2_hz"]) if acoustic_available and profile else None
    ping_f3 = _to_dec(profile["f3_hz"]) if acoustic_available and profile else None
    ping_tol_pct = _to_dec(profile["tolerance_pct"]) if acoustic_available and profile else None

    expected_mag = profile["magnetic_response"] if profile else None
    if expected_mag is None:
        if "1943" in title_upper and "STEEL" in title_upper:
            expected_mag = "STRONGLY_MAGNETIC"
        elif "1943" in title_upper and ("COPPER" in title_upper or "BRONZE" in title_upper):
            expected_mag = "NON_MAGNETIC"
        elif "1944" in title_upper and "STEEL" in title_upper:
            expected_mag = "STRONGLY_MAGNETIC"
        elif (item.metal_type or "").upper() in {"SILVER", "GOLD"}:
            expected_mag = "DIAMAGNETIC_SLIDE" if item.metal_type == "SILVER" else "NON_MAGNETIC"

    return {
        "profile_key": profile["key"] if profile else None,
        "profile_title": profile["title"] if profile else item.title,
        "alloy": profile["alloy"] if profile else item.metal_type,
        "weight_g": str(weight_g) if weight_g is not None else None,
        "weight_tolerance_g": str(weight_tol) if weight_tol is not None else None,
        "diameter_mm": str(diameter_mm) if diameter_mm is not None else None,
        "diameter_tolerance_mm": str(DEFAULT_DIAMETER_TOL_MM),
        "thickness_mm": str(thickness_mm) if thickness_mm is not None else None,
        "thickness_tolerance_mm": str(DEFAULT_THICKNESS_TOL_MM),
        "edge_type": profile.get("edge_type") if profile else (item.edge_type or None),
        "reed_count": profile.get("reed_count") if reed_available and profile else None,
        "reed_scoring_available": reed_available,
        "reed_source": profile.get("reed_source") if profile else None,
        "specific_gravity_target": str(sg_target) if sg_target is not None else None,
        "sg_tolerance": str(sg_tol),
        "magnetic_response_expected": expected_mag,
        "acoustic_scoring_available": acoustic_available,
        "measurement_source": profile.get("measurement_source") if profile else None,
        "measured_at": profile.get("measured_at") if profile else None,
        "f1_hz": str(ping_f1) if ping_f1 is not None else None,
        "f2_hz": str(ping_f2) if ping_f2 is not None else None,
        "f3_hz": str(ping_f3) if ping_f3 is not None else None,
        "ping_tolerance_pct": str(ping_tol_pct) if ping_tol_pct is not None else None,
        "counterfeit_alert": auth_info.get("counterfeit_alert"),
        "security_features": auth_info.get("security_features") or [],
    }


def _sg_counterfeit_hint(measured_sg: Decimal, expected_sg: Decimal) -> str:
    if abs(measured_sg - Decimal("19.25")) <= Decimal("0.20") and abs(expected_sg - Decimal("17.45")) <= Decimal("0.30"):
        return "Possible tungsten-core substitute for 22K gold."
    if measured_sg < Decimal("9.4") and expected_sg >= Decimal("10.0"):
        return "Density matches copper-nickel/brass base metal instead of silver."
    if Decimal("11.1") <= measured_sg <= Decimal("11.6") and expected_sg >= Decimal("10.0"):
        return "Density resembles lead/solder alloy."
    return "Specific gravity outside expected alloy tolerance."


def evaluate_physical_verification(item: CollectionItem, payload: dict[str, Any]) -> dict[str, Any]:
    """Deterministically evaluate submitted physical checks against catalog specs."""
    expected = resolve_expected_specs(item)
    checks: list[dict[str, Any]] = []

    sg_method = (payload.get("sg_method") or "TARED_WATER_CUP").strip().upper()
    measured_sg = _to_dec(payload.get("measured_sg"))
    if payload.get("dry_weight_g") is not None or payload.get("wet_weight_g") is not None:
        computed = compute_specific_gravity(
            payload.get("dry_weight_g"),
            payload.get("wet_weight_g"),
            sg_method=sg_method,
        )
        if computed is not None:
            measured_sg = computed

    # 1. Weight check (with 1.5x wear warning band)
    m_wt = _to_dec(payload.get("measured_weight_g"))
    e_wt = _to_dec(expected.get("weight_g"))
    wt_tol = _to_dec(expected.get("weight_tolerance_g"))
    if m_wt is not None and e_wt is not None and wt_tol is not None:
        diff = abs(m_wt - e_wt)
        if diff <= wt_tol:
            wt_status, wt_msg = "PASSED", f"Weight within ±{wt_tol} g tolerance."
        elif diff <= wt_tol * Decimal("1.5"):
            wt_status, wt_msg = "WARNING", f"Weight slightly outside mint tolerance (diff {diff:.3f} g — plausible heavy wear)."
        else:
            wt_status, wt_msg = "FAILED", f"Weight out of tolerance: {m_wt} g vs expected {e_wt} ± {wt_tol} g."
        checks.append(
            {
                "field": "weight_g",
                "measured": str(m_wt),
                "expected": str(e_wt),
                "tolerance": str(wt_tol),
                "status": wt_status,
                "scored": True,
                "message": wt_msg,
            }
        )

    # 2. Diameter check
    m_dia = _to_dec(payload.get("measured_diameter_mm"))
    e_dia = _to_dec(expected.get("diameter_mm"))
    if m_dia is not None and e_dia is not None:
        diff = abs(m_dia - e_dia)
        st = "PASSED" if diff <= DEFAULT_DIAMETER_TOL_MM else "FAILED"
        checks.append(
            {
                "field": "diameter_mm",
                "measured": str(m_dia),
                "expected": str(e_dia),
                "tolerance": str(DEFAULT_DIAMETER_TOL_MM),
                "status": st,
                "scored": True,
                "message": "Diameter within tolerance." if st == "PASSED" else f"Diameter mismatch: {m_dia} mm vs {e_dia} mm.",
            }
        )

    # 3. Thickness check
    m_thk = _to_dec(payload.get("measured_thickness_mm"))
    e_thk = _to_dec(expected.get("thickness_mm"))
    if m_thk is not None and e_thk is not None:
        diff = abs(m_thk - e_thk)
        st = "PASSED" if diff <= DEFAULT_THICKNESS_TOL_MM else "FAILED"
        checks.append(
            {
                "field": "thickness_mm",
                "measured": str(m_thk),
                "expected": str(e_thk),
                "tolerance": str(DEFAULT_THICKNESS_TOL_MM),
                "status": st,
                "scored": True,
                "message": "Thickness within tolerance." if st == "PASSED" else f"Thickness mismatch: {m_thk} mm vs {e_thk} mm.",
            }
        )

    # 4. Specific Gravity check
    e_sg = _to_dec(expected.get("specific_gravity_target"))
    sg_tol = _to_dec(expected.get("sg_tolerance")) or DEFAULT_SG_TOL
    if measured_sg is not None and e_sg is not None:
        diff = abs(measured_sg - e_sg)
        st = "PASSED" if diff <= sg_tol else "FAILED"
        msg = "Specific gravity within alloy tolerance." if st == "PASSED" else _sg_counterfeit_hint(measured_sg, e_sg)
        checks.append(
            {
                "field": "specific_gravity",
                "measured": str(measured_sg),
                "expected": str(e_sg),
                "tolerance": str(sg_tol),
                "status": st,
                "scored": True,
                "message": msg,
            }
        )

    # 5. Magnetic response check
    m_mag = (payload.get("magnetic_response") or "UNKNOWN").strip().upper()
    e_mag = expected.get("magnetic_response_expected")
    if m_mag != "UNKNOWN" and e_mag:
        if e_mag == "STRONGLY_MAGNETIC":
            st = "PASSED" if m_mag == "STRONGLY_MAGNETIC" else "FAILED"
            msg = "Matches expected steel magnetic response." if st == "PASSED" else "Expected magnetic steel planchet."
        elif m_mag == "STRONGLY_MAGNETIC":
            st = "FAILED"
            msg = "Counterfeit alert: strongly magnetic response on non-magnetic coin!"
        elif m_mag == "WEAKLY_MAGNETIC":
            st = "WARNING"
            msg = "Weak magnetic pull detected — verify with SG/XRF."
        else:
            st = "PASSED"
            msg = "Magnetic response consistent with non-magnetic/diamagnetic alloy."
        checks.append(
            {
                "field": "magnetic_response",
                "measured": m_mag,
                "expected": e_mag,
                "tolerance": "exact",
                "status": st,
                "scored": True,
                "message": msg,
            }
        )

    # 6. Reed count check (scored only when sourced)
    m_reed = payload.get("reed_count_measured")
    e_reed = expected.get("reed_count")
    if m_reed is not None:
        if expected.get("reed_scoring_available") and e_reed is not None:
            m_reed_int = int(m_reed)
            if isinstance(e_reed, (list, tuple)) and len(e_reed) == 2:
                lo, hi = int(e_reed[0]), int(e_reed[1])
                matched_reed = lo <= m_reed_int <= hi
                exp_str = f"{lo}-{hi}"
                tol_str = "range"
            else:
                matched_reed = m_reed_int == int(e_reed)
                exp_str = str(e_reed)
                tol_str = "0"
            st = "PASSED" if matched_reed else "FAILED"
            checks.append(
                {
                    "field": "reed_count",
                    "measured": str(m_reed_int),
                    "expected": exp_str,
                    "tolerance": tol_str,
                    "status": st,
                    "scored": True,
                    "message": "Reed count matches spec." if st == "PASSED" else f"Reed count mismatch: {m_reed_int} vs {exp_str}.",
                }
            )
        else:
            checks.append(
                {
                    "field": "reed_count",
                    "measured": str(m_reed),
                    "expected": None,
                    "tolerance": None,
                    "status": "INFORMATIONAL",
                    "scored": False,
                    "message": "Reed count recorded as informational (no sourced expected reed count).",
                }
            )

    # 7. Multi-mode acoustic ping check (scored only against a measured profile)
    acoustic_available = bool(expected.get("acoustic_scoring_available"))
    ping_tol_pct = _to_dec(expected.get("ping_tolerance_pct"))
    for mode_key, measured_key in (
        ("f1_hz", "f1_hz"),
        ("f2_hz", "f2_hz"),
        ("f3_hz", "f3_hz"),
    ):
        m_hz = _to_dec(payload.get(measured_key))
        if mode_key == "f1_hz" and m_hz is None:
            m_hz = _to_dec(payload.get("resonance_hz"))
        if m_hz is None:
            continue
        e_hz = _to_dec(expected.get(mode_key))
        if acoustic_available and e_hz is not None and e_hz > 0 and ping_tol_pct is not None and ping_tol_pct > 0:
            pct = (abs(m_hz - e_hz) / e_hz) * Decimal("100")
            if pct <= ping_tol_pct:
                st, msg = "PASSED", f"{mode_key} within ±{ping_tol_pct}%."
            elif pct <= ping_tol_pct * Decimal("1.5"):
                st, msg = "WARNING", f"{mode_key} slightly off ({pct:.1f}% delta) — re-test out of capsule."
            else:
                st, msg = "FAILED", f"{mode_key} mismatch: {m_hz} Hz vs expected {e_hz} Hz ({pct:.1f}% delta)."
            checks.append(
                {
                    "field": mode_key,
                    "measured": str(m_hz),
                    "expected": str(e_hz),
                    "tolerance": f"{ping_tol_pct}%",
                    "status": st,
                    "scored": True,
                    "message": msg,
                }
            )
        else:
            checks.append(
                {
                    "field": mode_key,
                    "measured": str(m_hz),
                    "expected": None,
                    "tolerance": None,
                    "status": "UNSCORED",
                    "scored": False,
                    "message": "Acoustic ping recorded as unscored (no measured profile available).",
                }
            )

    scored_checks = [c for c in checks if c.get("scored", True)]
    if scored_checks:
        statuses = {c["status"] for c in scored_checks}
        if "FAILED" in statuses:
            overall = "FAILED"
        elif "WARNING" in statuses:
            overall = "WARNING"
        else:
            overall = "PASSED"
    else:
        method = str(payload.get("method") or "").strip().upper()
        if method in {"SIGMA", "XRF"}:
            overall = "PASSED" if payload.get("passed", True) else "FAILED"
        else:
            overall = "INCONCLUSIVE"

    return {
        "overall_status": overall,
        "passed": overall == "PASSED",
        "computed_sg": measured_sg,
        "checks": checks,
        "expected_specs": expected,
    }
