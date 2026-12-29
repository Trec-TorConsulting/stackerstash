"""Regression tests for kb-fix-5-identity-preserving-rules."""

from __future__ import annotations

import json
from decimal import Decimal
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.accounts.models import User, Workspace
from apps.catalog.fractional_metal import apply_fractional_specs_to_item, normalize_fractional_metal_candidate
from apps.catalog.hydration import _resolve_single_mint_name
from apps.catalog.models import CollectionItem, StaticNumismaticSpec
from apps.catalog.reference_data.authentication import (
    get_authentication_profile,
    get_physical_profile_for_item,
)
from apps.catalog.reference_data.constants import (
    detect_transition_year_metal,
    parse_canonical_denomination,
)
from apps.catalog.reference_data.grading import (
    extract_grade_modifiers,
    get_eligible_designations_for_series,
    validate_designation_for_series,
)
from apps.catalog.reference_data.refiners import (
    _normalize_accreditation,
    _parse_weight_tokens,
    lookup_refiner_stamp,
)
from apps.catalog.reference_data.value_drivers import (
    detect_valuation_anomalies,
    detect_value_drivers,
)
from apps.catalog.reference_models import CorpusRepairEntry, CorpusRepairRun
from apps.catalog.spot_checks import build_spot_checks
from apps.catalog.us_circulating import (
    apply_emerging_liberty_specs_to_item,
    is_emerging_liberty_dime,
    is_precious_collector_issue,
    is_semiquincentennial_half_dollar,
    normalize_us_circulating_candidate,
)
from apps.catalog.weight_and_metal import (
    normalize_item_physical_specs,
    parse_stamped_purity,
)


class TestWholeTermDenominationAndTransitions:
    @pytest.mark.parametrize(
        ("denom", "expected"),
        [
            ("Half Cent", "HALF_CENT"),
            ("Half Dime", "HALF_DIME"),
            ("Quarter Eagle", "QUARTER_EAGLE"),
            ("Half Eagle", "HALF_EAGLE"),
            ("Double Eagle", "DOUBLE_EAGLE"),
            ("Three Dollar", "THREE_DOLLAR"),
            ("Two Cent", "TWO_CENT"),
            ("Three Cent", "THREE_CENT"),
            ("Twenty Cent", "TWENTY_CENT"),
            ("Half Dollar", "HALF_DOLLAR"),
            ("Quarter Dollar", "QUARTER"),
            ("One Dime", "DIME"),
            ("Nickel", "NICKEL"),
            ("1 Cent", "CENT"),
            ("10 Pesos", "TEN_PESOS"),
            ("1 Peso", "ONE_PESO"),
        ],
    )
    def test_parse_canonical_denomination(self, denom: str, expected: str) -> None:
        assert parse_canonical_denomination(denom) == expected

    def test_half_cent_half_dime_quarter_eagle_never_match_silver(self) -> None:
        assert detect_transition_year_metal("United States", "Half Cent", 1850) is None
        assert detect_transition_year_metal("United States", "Quarter Eagle", 1900) is None
        assert detect_transition_year_metal("United States", "Half Eagle", 1900) is None
        assert detect_transition_year_metal("United States", "Double Eagle", 1908) is None
        assert detect_transition_year_metal("United States", "Half Dime", 1850) is None

    def test_early_1859_cent_no_bronze_transition(self) -> None:
        assert detect_transition_year_metal("United States", "Cent", 1859) is None
        checks = build_spot_checks(
            {"country": "United States", "denomination": "Cent", "year": 1859, "title": "1859 Indian Head Cent"}
        )
        assert not any("3.11 g" in " ".join(c["how_to_check"]) for c in checks)

    def test_unknown_country_abstains(self) -> None:
        assert detect_transition_year_metal("", "Quarter", 1964) is None
        assert detect_transition_year_metal("Atlantis", "Quarter", 1964) is None

    def test_canadian_silver_eras_and_1968_dollar(self) -> None:
        early = detect_transition_year_metal("Canada", "Dime", 1910)
        assert early is not None and early["purity"] == Decimal("0.925000")
        mid = detect_transition_year_metal("Canada", "Quarter", 1966)
        assert mid is not None and mid["purity"] == Decimal("0.800000")
        dollar_68 = detect_transition_year_metal("Canada", "Dollar", 1968)
        assert dollar_68 is not None and dollar_68["metal_type"] == "NONE"

    def test_canadian_quarter_and_mexican_ten_pesos_normalization(self) -> None:
        ca_q = SimpleNamespace(
            category="COIN",
            country="Canada",
            title="1966 Canada 25 Cents",
            series="Elizabeth II",
            denomination="Quarter",
            year="1966",
            mint_mark="",
            metal_type="SILVER",
            weight_value=Decimal("5.83"),
            weight_unit="G",
            purity=Decimal("0.800000"),
            gross_weight_grams=Decimal("5.83"),
            fine_troy_oz=Decimal("0.15"),
            melt_value_unit=Decimal("4.50"),
            notes="",
            grade="",
            attributes={},
            specs_provenance={},
        )
        normalize_item_physical_specs(ca_q)
        assert ca_q.metal_type == "SILVER"

        mx_10 = SimpleNamespace(
            category="COIN",
            country="Mexico",
            title="1960 Mexico 10 Pesos",
            series="Hidalgo",
            denomination="10 Pesos",
            year="1960",
            mint_mark="Mo",
            metal_type="SILVER",
            weight_value=Decimal("28.888"),
            weight_unit="G",
            purity=Decimal("0.900000"),
            gross_weight_grams=Decimal("28.888"),
            fine_troy_oz=Decimal("0.8359"),
            melt_value_unit=Decimal("25.00"),
            notes="",
            grade="",
            attributes={},
            specs_provenance={},
        )
        normalize_item_physical_specs(mx_10)
        assert mx_10.weight_value == Decimal("28.888")
        assert mx_10.purity == Decimal("0.900000")

    def test_2026_silver_proof_preserved_and_2014_clad_cleared(self) -> None:
        assert is_precious_collector_issue("2026-S Silver Proof Emerging Liberty Dime") is True
        assert is_emerging_liberty_dime("2026-S Silver Proof Emerging Liberty Dime") is False
        assert is_semiquincentennial_half_dollar("2026-S Silver Proof Semiquincentennial Half Dollar") is False

        cand = {
            "category": "COIN",
            "title": "2026-S Silver Proof Emerging Liberty Dime",
            "country": "United States",
            "year": "2026",
            "denomination": "10 Cents",
            "metal_type": "SILVER",
            "notes": "",
            "series": "Emerging Liberty",
            "mint_or_refiner": "U.S. Mint",
            "grade": "PF70",
        }
        out = normalize_us_circulating_candidate(dict(cand))
        assert out["metal_type"] == "SILVER"

        proof_item = SimpleNamespace(
            category="COIN",
            country="United States",
            title="2026-S Silver Proof Dime",
            series="Emerging Liberty",
            denomination="10 Cents",
            year="2026",
            mint_mark="S",
            metal_type="SILVER",
            weight_value=Decimal("2.50"),
            weight_unit="G",
            purity=Decimal("0.999000"),
            gross_weight_grams=Decimal("2.50"),
            fine_troy_oz=Decimal("0.0803"),
            melt_value_unit=Decimal("2.50"),
            notes="",
            grade="PF69",
            cert_verification_status="",
            attributes={},
            specs_provenance={},
        )
        assert apply_emerging_liberty_specs_to_item(proof_item) is False
        normalize_item_physical_specs(proof_item)
        assert proof_item.metal_type == "SILVER"

        clad_q = SimpleNamespace(
            category="COIN",
            country="United States",
            title="2014-P Washington Quarter",
            series="America the Beautiful",
            denomination="Quarter",
            year="2014",
            mint_mark="P",
            metal_type="SILVER",
            weight_value=Decimal("5.67"),
            weight_unit="G",
            purity=Decimal("0.900000"),
            gross_weight_grams=Decimal("5.67"),
            fine_troy_oz=Decimal("0.16"),
            melt_value_unit=Decimal("5.00"),
            notes="",
            grade="MS65",
            attributes={},
            specs_provenance={},
        )
        normalize_item_physical_specs(clad_q)
        assert clad_q.metal_type == "NONE"


class TestAttributionAndGrading:
    def test_fs_901_scoped_to_2000_sacagawea(self) -> None:
        buffalo = detect_value_drivers("1937-D Buffalo Nickel FS-901")
        assert buffalo["error_code"] != "WOUNDED_EAGLE"

        sac = detect_value_drivers("2000-P Sacagawea Dollar FS-901")
        assert sac["error_code"] == "WOUNDED_EAGLE"

        cheerios_wrong = detect_value_drivers("1999 Lincoln Cent FS-902")
        assert cheerios_wrong["error_code"] != "CHEERIOS_DOLLAR"

        cheerios_ok = detect_value_drivers("2000-P Sacagawea Dollar FS-902")
        assert cheerios_ok["error_code"] == "CHEERIOS_DOLLAR"

    def test_modern_morgan_and_peace_dollar_years(self) -> None:
        assert not detect_valuation_anomalies(title="2021 Morgan Dollar", series="Morgan Dollar", year="2021")["has_year_mismatch"]
        assert not detect_valuation_anomalies(title="2023 Peace Dollar", series="Peace Dollar", year="2023")["has_year_mismatch"]
        assert detect_valuation_anomalies(title="1990 Morgan Dollar", series="Morgan Dollar", year="1990")["has_year_mismatch"]

    def test_grade_modifiers_whole_token_and_longest_first(self) -> None:
        mods_fs = extract_grade_modifiers("MS65 FS-101")
        assert mods_fs["strike_designation"] == "NONE"

        mods_dcam = extract_grade_modifiers("PF65 Deep Cameo")
        assert mods_dcam["strike_designation"] == "DCAM"

        elig_base = get_eligible_designations_for_series("Base metal coin", title="Base metal coin")
        assert "DMPL" not in elig_base["strike_designations"]
        assert "DPL" not in elig_base["strike_designations"]

        elig_fe = get_eligible_designations_for_series("Flying Eagle Cent", title="1857 Flying Eagle Cent")
        assert "RD" not in elig_fe["color_designations"]

        with pytest.raises(ValueError):
            validate_designation_for_series("Base metal coin", strike_designation="DMPL")
        with pytest.raises(ValueError):
            validate_designation_for_series("Flying Eagle Cent", color_designation="RD")


class TestRefinersFractionalMintsAndProfiles:
    def test_refiner_fractions_grains_purity_heraeus_and_former(self) -> None:
        wt, unit = _parse_weight_tokens("1/10 oz Fine Gold")
        assert wt == pytest.approx(0.1)
        assert unit == "ozt"

        wt_gr, unit_gr = _parse_weight_tokens("100 grains silver")
        assert wt_gr == pytest.approx(6.479891)
        assert unit_gr == "g"

        assert parse_stamped_purity("Fine Gold 999.9") == Decimal("0.9999")
        assert parse_stamped_purity("Fine Platinum 999.5") == Decimal("0.9995")
        assert parse_stamped_purity("Fine Silver 999") == Decimal("0.999")

        h = lookup_refiner_stamp("Heraeus 1 oz Fine Gold 999.9")
        assert h is not None and h["refiner_id"] == "heraeus"

        ah = lookup_refiner_stamp("Argor-Heraeus 1 oz Fine Gold 999.9")
        assert ah is not None and ah["refiner_id"] == "argor_heraeus"

        assert _normalize_accreditation("Former LBMA Good Delivery") == "FORMER_LBMA"
        assert _normalize_accreditation("Legacy LBMA Refiner (Sold to Asahi 2015)") == "FORMER_LBMA"

    def test_fractional_metal_leaves_unknown_metal_unset(self) -> None:
        cand = normalize_fractional_metal_candidate(
            {"title": "1/100 oz Mystery Round", "denomination": "1/100 oz", "metal_type": "NONE"}
        )
        assert cand["metal_type"] == "NONE"

        item = SimpleNamespace(
            title="1/100 oz Mystery Round",
            notes="",
            series="",
            denomination="1/100 oz",
            mint_or_refiner="",
            metal_type="NONE",
            weight_value=Decimal("0"),
            weight_unit="OZ_T",
            diameter_mm=None,
            gross_weight_grams=None,
            purity=Decimal("0"),
            category="ROUND",
            attributes={},
            specs_provenance={},
        )
        apply_fractional_specs_to_item(item)
        assert item.metal_type == "NONE"

    def test_single_mint_name_scoped_by_country(self) -> None:
        assert _resolve_single_mint_name("D", "Germany", "1970 5 Mark") == "Bayerisches Hauptmünzamt (Munich)"
        assert _resolve_single_mint_name("D", "France", "Test") is None
        assert _resolve_single_mint_name("D", "United States", "1964 Quarter") == "U.S. Mint"
        assert _resolve_single_mint_name("M", "Mexico", "1960 Peso") == "Mexican Mint"

    def test_physical_profile_matching_and_alert_propagation(self) -> None:
        assert get_physical_profile_for_item(title="1/10 oz Krugerrand", metal_type="GOLD") is None
        assert get_physical_profile_for_item(title="2010 Gold Britannia 1 oz", year=2010, metal_type="GOLD") is None
        brit_2024 = get_physical_profile_for_item(title="2024 Gold Britannia 1 oz", year=2024, metal_type="GOLD")
        assert brit_2024 is not None and brit_2024["key"] == "BRITISH_GOLD_BRITANNIA_1OZ"

        classic = get_authentication_profile("1908 Double Eagle $20 Gold")
        assert classic["security_features"] == []
        assert classic["has_counterfeit_alert"] is True
        assert classic["is_high_risk_counterfeit"] is True

        checks = build_spot_checks(
            {"title": "1908 Double Eagle", "series": "Saint-Gaudens", "year": 1908},
            specs={"authentication": classic},
        )
        assert any(c["kind"] == "AUTHENTICITY" and "Pre-1933" in c["title"] for c in checks)


@pytest.mark.django_db
class TestRepairRuleCorruptedItemsCommand:
    def test_dry_run_apply_lock_unresolved_and_rollback(self) -> None:
        from apps.catalog.management.commands.repair_rule_corrupted_items import _deserialize_val

        assert _deserialize_val("gross_weight_grams", None) is None
        user = User.objects.create_user(email="kb5@example.com", password="pw")
        ws = Workspace.objects.create(name="KB5 WS", owner=user)

        StaticNumismaticSpec.objects.create(
            ref_key="us_2026s_silver_dime",
            title="2026-S Silver Proof Emerging Liberty Dime",
            country="United States",
            series="Emerging Liberty",
            year_start=2026,
            year_end=2026,
            valid_mint_marks=["S"],
            denomination="10 Cents",
            metal_type="SILVER",
            purity=Decimal("0.999000"),
            gross_weight_grams=Decimal("2.5000"),
        )

        # 1. Item restored via transition rule
        ca_item = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="1966 Canada Quarter",
            country="Canada",
            denomination="Quarter",
            year="1966",
            metal_type="NONE",
            purity=Decimal("0"),
            weight_value=Decimal("0"),
            weight_unit="G",
            specs_provenance={"metal_type": "SPEC_GUARDRAIL", "purity": "SPEC_GUARDRAIL"},
        )
        # 2. Item restored via static_ref_key
        ref_item = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="2026-S Silver Proof Dime",
            country="United States",
            denomination="10 Cents",
            year="2026",
            mint_mark="S",
            static_ref_key="us_2026s_silver_dime",
            metal_type="NONE",
            purity=Decimal("0"),
            weight_value=Decimal("0"),
            weight_unit="G",
            specs_provenance={
                "metal_type": "US_CIRCULATING",
                "purity": "USER",
                "weight_value": "US_CIRCULATING",
                "weight_unit": "US_CIRCULATING",
                "gross_weight_grams": "",
            },
        )
        # 3. Unresolved precious collector item (no static_ref_key)
        unresolved = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="2026-S Silver Proof Half Dollar",
            country="United States",
            denomination="50 Cents",
            year="2026",
            metal_type="NONE",
            specs_provenance={"metal_type": "US_CIRCULATING"},
        )
        # 4. Bogus fractional default GOLD
        frac_item = CollectionItem.objects.create(
            workspace=ws,
            category="ROUND",
            title="1/100 oz Mystery Token",
            metal_type="GOLD",
            specs_provenance={"metal_type": "FRACTIONAL_CATALOG"},
        )
        # 5. Non-US single-letter mint mislabeled U.S. Mint + German Munich replacement
        de_item = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="1970 Germany 5 Mark",
            country="Germany",
            mint_mark="D",
            mint_or_refiner="U.S. Mint",
            specs_provenance={"mint_or_refiner": "CORPUS"},
        )
        fr_item = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="1970 France Coin",
            country="France",
            mint_mark="D",
            mint_or_refiner="U.S. Mint",
            specs_provenance={"mint_or_refiner": "CORPUS"},
        )
        # 6. Locked item must be skipped
        locked_item = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="1966 Canada Quarter Locked",
            country="Canada",
            denomination="Quarter",
            year="1966",
            metal_type="NONE",
            is_locked=True,
            specs_provenance={"metal_type": "SPEC_GUARDRAIL"},
        )
        # 7. USER-provenance field must be preserved
        user_item = CollectionItem.objects.create(
            workspace=ws,
            category="COIN",
            title="1966 Canada Quarter User",
            country="Canada",
            denomination="Quarter",
            year="1966",
            metal_type="NONE",
            specs_provenance={"metal_type": "USER"},
        )
        # 8. Unrelated item without auto provenance
        CollectionItem.objects.create(workspace=ws, category="COIN", title="Plain Coin", specs_provenance={})

        # Dry run writes nothing
        out = StringIO()
        call_command("repair_rule_corrupted_items", "--dry-run", f"--workspace={ws.id}", stdout=out)
        dry = json.loads(out.getvalue())
        assert dry["dry_run"] is True
        assert dry["repaired_items"] == 5
        assert dry["locked_items"] == 1
        assert len(dry["unresolved_items"]) == 1
        assert CorpusRepairRun.objects.count() == 0

        # Apply
        out = StringIO()
        call_command("repair_rule_corrupted_items", f"--workspace={ws.id}", stdout=out)
        applied = json.loads(out.getvalue())
        assert applied["run_id"]
        ca_item.refresh_from_db()
        ref_item.refresh_from_db()
        frac_item.refresh_from_db()
        de_item.refresh_from_db()
        fr_item.refresh_from_db()
        locked_item.refresh_from_db()
        user_item.refresh_from_db()
        unresolved.refresh_from_db()

        assert ca_item.metal_type == "SILVER"
        assert ca_item.purity == Decimal("0.800000")
        assert ref_item.metal_type == "SILVER"
        assert ref_item.weight_value == Decimal("2.500000")
        assert frac_item.metal_type == "NONE"
        assert de_item.mint_or_refiner == "Bayerisches Hauptmünzamt (Munich)"
        assert fr_item.mint_or_refiner == ""
        assert locked_item.metal_type == "NONE"
        assert user_item.metal_type == "NONE"
        assert unresolved.metal_type == "NONE"

        # Drift one field so rollback skip path is exercised
        fr_item.mint_or_refiner = "Manual Mint"
        fr_item.save(update_fields=["mint_or_refiner"])

        rb_out = StringIO()
        call_command("repair_rule_corrupted_items", f"--rollback={applied['run_id']}", stdout=rb_out)
        rb = json.loads(rb_out.getvalue())
        assert rb["status"] == "ROLLED_BACK"
        assert rb["skipped"] >= 1
        ca_item.refresh_from_db()
        assert ca_item.metal_type == "NONE"
        assert CorpusRepairEntry.objects.filter(run_id=applied["run_id"], rolled_back=True).exists()

        # Re-rollback and missing run errors
        with pytest.raises(CommandError):
            call_command("repair_rule_corrupted_items", f"--rollback={applied['run_id']}")
        with pytest.raises(CommandError):
            call_command("repair_rule_corrupted_items", "--rollback=00000000-0000-0000-0000-000000000000")
