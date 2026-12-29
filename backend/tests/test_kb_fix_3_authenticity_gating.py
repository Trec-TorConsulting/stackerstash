"""Tests for kb-fix-3: suspend unsourced authenticity scoring and re-evaluation command."""

from __future__ import annotations

import json
from decimal import Decimal
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.catalog.hydration import enrich_item_from_new_corpus_fields
from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.authentication import (
    get_authentication_profile,
    has_measured_acoustic_profile,
    has_sourced_reed_count,
)
from apps.catalog.reference_models import CorpusRepairRun
from apps.catalog.spot_checks import build_spot_checks
from apps.verification.evaluator import evaluate_physical_verification, resolve_expected_specs
from apps.verification.models import PhysicalVerificationLog

ROOT = Path(__file__).resolve().parents[2]


def test_no_unsourced_ping_or_reed_targets_in_profiles_or_compiled_output():
    paths = [
        ROOT / "data/corpus/acoustic_ping_profiles.json",
        ROOT / "backend/apps/catalog/reference_data/acoustic_ping_profiles.json",
        ROOT / "frontend/src/data/acousticPingProfiles.json",
        ROOT / "mobile/src/data/acousticPingProfiles.json",
    ]
    raw_texts = [p.read_text(encoding="utf-8") for p in paths]
    assert raw_texts[0] == raw_texts[1] == raw_texts[2] == raw_texts[3]

    canon = json.loads(raw_texts[0])
    for prof in canon["profiles"]:
        assert "measurement_source" in prof
        assert "measured_at" in prof
        assert "reed_source" in prof
        assert not has_measured_acoustic_profile(prof), f"Unsourced ping in {prof['key']}"
        assert not has_sourced_reed_count(prof), f"Unsourced reed count in {prof['key']}"
        assert prof["f1_hz"] is None
        assert prof["f2_hz"] is None
        assert prof["f3_hz"] is None
        assert prof["tolerance_pct"] is None
        assert prof["reed_count"] is None

    # Compiled verification_profiles chunk must match
    vp_chunk = json.loads(
        (ROOT / "backend/apps/catalog/fixtures/reference/compiled/chunks/verification_profiles.json").read_text(
            encoding="utf-8"
        )
    )
    for prof in vp_chunk:
        assert not has_measured_acoustic_profile(prof)
        assert not has_sourced_reed_count(prof)

    # Compiled counterfeit_diagnostics must not contain unsourced numeric ping targets
    cd_chunk = json.loads(
        (ROOT / "backend/apps/catalog/fixtures/reference/compiled/chunks/counterfeit_diagnostics.json").read_text(
            encoding="utf-8"
        )
    )
    for row in cd_chunk:
        assert str(row.get("ping_frequency_hz") or "N/A").upper() in {"N/A", "NONE", ""}

    # get_authentication_profile hides unsourced ping specs
    ase_auth = get_authentication_profile("American Silver Eagle 1 oz")
    assert ase_auth["ping_specs"] is None
    assert ase_auth["ping_frequencies_hz"] is None


def test_helper_edge_cases():
    assert has_measured_acoustic_profile(None) is False
    assert has_measured_acoustic_profile({"measurement_source": "Lab", "f1_hz": "bad", "tolerance_pct": 2.5}) is False
    assert has_measured_acoustic_profile({"measurement_source": "Lab", "f1_hz": 4500, "tolerance_pct": 2.5}) is True
    assert has_sourced_reed_count(None) is False
    assert has_sourced_reed_count({"reed_source": "Mint", "reed_count": 119}) is True


@pytest.mark.django_db
def test_unsourced_ping_and_reed_do_not_affect_verdict(user_a):
    _user, ws, _token = user_a
    ase = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
        ping_frequency_hz_target=Decimal("4680.00"),
    )
    specs = resolve_expected_specs(ase)
    assert specs["acoustic_scoring_available"] is False
    assert specs["f1_hz"] is None
    assert specs["reed_scoring_available"] is False
    assert specs["reed_count"] is None

    # Ping-only submission -> UNSCORED check -> INCONCLUSIVE verdict even with passed=True
    ping_res = evaluate_physical_verification(
        ase,
        {"method": "ACOUSTIC_PING", "passed": True, "f1_hz": "9999", "resonance_hz": "9999"},
    )
    assert ping_res["overall_status"] == "INCONCLUSIVE"
    assert ping_res["passed"] is False
    assert ping_res["checks"][0]["status"] == "UNSCORED"
    assert ping_res["checks"][0]["scored"] is False

    # Reed-only submission -> INFORMATIONAL check -> INCONCLUSIVE verdict
    reed_res = evaluate_physical_verification(
        ase,
        {"method": "MANUAL", "passed": True, "reed_count_measured": 160},
    )
    assert reed_res["overall_status"] == "INCONCLUSIVE"
    assert reed_res["checks"][0]["status"] == "INFORMATIONAL"
    assert reed_res["checks"][0]["scored"] is False

    # Empty submission with passed=True -> INCONCLUSIVE
    empty_res = evaluate_physical_verification(ase, {"method": "MANUAL", "passed": True})
    assert empty_res["overall_status"] == "INCONCLUSIVE"
    assert empty_res["passed"] is False

    # Manual Sigma / XRF attestation keeps existing behavior
    sigma_res = evaluate_physical_verification(ase, {"method": "SIGMA", "passed": True, "sigma_reading": "OK"})
    assert sigma_res["overall_status"] == "PASSED"
    assert sigma_res["passed"] is True
    xrf_fail = evaluate_physical_verification(ase, {"method": "XRF", "passed": False})
    assert xrf_fail["overall_status"] == "FAILED"


@pytest.mark.django_db
def test_measured_ping_and_sourced_reed_scoring_paths(user_a):
    _user, ws, _token = user_a
    ase = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
    )
    measured_prof = {
        "key": "ASE_MEASURED",
        "title": "ASE Measured",
        "alloy": "Ag999",
        "weight_g": 31.103,
        "weight_tolerance_g": 0.15,
        "diameter_mm": 40.6,
        "thickness_mm": 2.98,
        "edge_type": "Reeded",
        "reed_count": 201,
        "reed_source": "U.S. Mint Technical Spec",
        "sg_target": 10.49,
        "sg_tolerance": 0.08,
        "magnetic_response": "DIAMAGNETIC_SLIDE",
        "f1_hz": 4680,
        "f2_hz": 6650,
        "f3_hz": 9120,
        "tolerance_pct": 2.5,
        "measurement_source": "StackerStash Lab Anechoic Rig",
        "measured_at": "2026-12-29",
    }
    with patch("apps.verification.evaluator.get_physical_profile_for_item", return_value=measured_prof):
        ok = evaluate_physical_verification(
            ase,
            {"method": "ACOUSTIC_PING", "resonance_hz": "4685", "reed_count_measured": 201},
        )
        assert ok["overall_status"] == "PASSED"
        warn = evaluate_physical_verification(ase, {"method": "ACOUSTIC_PING", "f1_hz": "4820"})
        assert warn["overall_status"] == "WARNING"
        bad = evaluate_physical_verification(
            ase,
            {"method": "ACOUSTIC_PING", "f1_hz": "5500", "reed_count_measured": 190},
        )
        assert bad["overall_status"] == "FAILED"

    # Range reed count
    range_prof = {**measured_prof, "reed_count": [199, 203]}
    with patch("apps.verification.evaluator.get_physical_profile_for_item", return_value=range_prof):
        r_ok = evaluate_physical_verification(ase, {"reed_count_measured": 201})
        assert r_ok["overall_status"] == "PASSED"
        r_bad = evaluate_physical_verification(ase, {"reed_count_measured": 180})
        assert r_bad["overall_status"] == "FAILED"


@pytest.mark.django_db
def test_hydration_and_spot_checks_do_not_copy_unsourced_ping(user_a):
    _user, ws, _token = user_a
    ase = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
    )
    enrich_item_from_new_corpus_fields(ase, save=True)
    ase.refresh_from_db()
    assert ase.ping_frequency_hz_target is None
    assert ase.weight_tolerance_g == Decimal("0.1500")

    checks = build_spot_checks({"title": "2024 American Silver Eagle", "series": "American Silver Eagle", "year": "2024"})
    for chk in checks:
        assert "acoustic ping target" not in " ".join(chk["how_to_check"]).lower()


@pytest.mark.django_db
def test_reevaluate_command_dry_run_apply_and_rollback(user_a):
    _user, ws, _token = user_a

    # 1. Ping-only pass -> should revert item to UNVERIFIED, keep original reading
    item_ping = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
        physical_auth_status=CollectionItem.PhysicalAuthStatus.PASSED,
        ping_frequency_hz_target=Decimal("4680.00"),
    )
    log_ping = PhysicalVerificationLog.objects.create(
        workspace=ws,
        item=item_ping,
        method=PhysicalVerificationLog.Method.ACOUSTIC_PING,
        passed=True,
        outcome=PhysicalVerificationLog.Outcome.PASSED,
        f1_hz=Decimal("4685.00"),
        resonance_hz=Decimal("4685.00"),
        evaluated_tolerance_details={
            "overall_status": "PASSED",
            "checks": [{"field": "f1_hz", "measured": "4685", "expected": "4680", "status": "PASSED"}],
        },
    )

    # 2. Mixed log: passing weight + failing unsourced ping -> becomes PASSED
    item_mixed = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle Mixed",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
        physical_auth_status=CollectionItem.PhysicalAuthStatus.FAILED,
    )
    log_mixed = PhysicalVerificationLog.objects.create(
        workspace=ws,
        item=item_mixed,
        method=PhysicalVerificationLog.Method.SPECIFIC_GRAVITY,
        passed=False,
        outcome=PhysicalVerificationLog.Outcome.FAILED,
        measured_weight_g=Decimal("31.10"),
        f1_hz=Decimal("5500.00"),
        evaluated_tolerance_details={
            "overall_status": "FAILED",
            "checks": [
                {"field": "weight_g", "measured": "31.10", "expected": "31.103", "status": "PASSED"},
                {"field": "f1_hz", "measured": "5500", "expected": "4680", "status": "FAILED"},
            ],
        },
    )

    # 3. Unaffected weight-only log
    item_clean = CollectionItem.objects.create(
        workspace=ws,
        title="Clean Coin",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
        physical_auth_status=CollectionItem.PhysicalAuthStatus.PASSED,
    )
    PhysicalVerificationLog.objects.create(
        workspace=ws,
        item=item_clean,
        method=PhysicalVerificationLog.Method.SPECIFIC_GRAVITY,
        passed=True,
        outcome=PhysicalVerificationLog.Outcome.PASSED,
        measured_weight_g=Decimal("31.10"),
        evaluated_tolerance_details={
            "overall_status": "PASSED",
            "checks": [{"field": "weight_g", "measured": "31.10", "expected": "31.103", "status": "PASSED"}],
        },
    )

    # Dry run does not mutate DB
    out_dry = StringIO()
    call_command("reevaluate_unsourced_verifications", "--dry-run", f"--workspace={ws.id}", stdout=out_dry)
    assert "[DRY RUN]" in out_dry.getvalue()
    assert "2 verification log(s)" in out_dry.getvalue()
    item_ping.refresh_from_db()
    assert item_ping.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED

    # Apply
    out_apply = StringIO()
    call_command("reevaluate_unsourced_verifications", f"--workspace={ws.id}", stdout=out_apply)
    assert "Re-evaluated 2 verification log(s)" in out_apply.getvalue()

    log_ping.refresh_from_db()
    item_ping.refresh_from_db()
    assert log_ping.outcome == PhysicalVerificationLog.Outcome.INCONCLUSIVE
    assert log_ping.passed is False
    assert log_ping.f1_hz == Decimal("4685.00")
    assert "original_evaluation" in log_ping.evaluated_tolerance_details
    assert "reevaluation" in log_ping.evaluated_tolerance_details
    assert item_ping.physical_auth_status == CollectionItem.PhysicalAuthStatus.UNVERIFIED
    assert item_ping.ping_frequency_hz_target is None

    log_mixed.refresh_from_db()
    item_mixed.refresh_from_db()
    assert log_mixed.outcome == PhysicalVerificationLog.Outcome.PASSED
    assert log_mixed.passed is True
    assert item_mixed.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED

    # Rollback restores exact pre-run state
    run = CorpusRepairRun.objects.get(summary_json__kind="verification_reevaluation")
    out_rb = StringIO()
    call_command("reevaluate_unsourced_verifications", "--rollback", f"--run-id={run.id}", stdout=out_rb)
    assert "Rolled back run" in out_rb.getvalue()

    log_ping.refresh_from_db()
    item_ping.refresh_from_db()
    assert log_ping.outcome == PhysicalVerificationLog.Outcome.PASSED
    assert log_ping.passed is True
    assert item_ping.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED
    assert item_ping.ping_frequency_hz_target == Decimal("4680.00")

    log_mixed.refresh_from_db()
    item_mixed.refresh_from_db()
    assert log_mixed.outcome == PhysicalVerificationLog.Outcome.FAILED
    assert item_mixed.physical_auth_status == CollectionItem.PhysicalAuthStatus.FAILED

    # Rollback with no applied run raises CommandError
    with pytest.raises(CommandError):
        call_command("reevaluate_unsourced_verifications", "--rollback")
    with pytest.raises(CommandError):
        call_command("reevaluate_unsourced_verifications", "--rollback", f"--run-id={run.id}")


@pytest.mark.django_db
def test_reevaluate_command_edge_branches(user_a):
    from apps.verification.management.commands.reevaluate_unsourced_verifications import (
        _log_used_unsourced_check,
    )

    _user, ws, _token = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
    )
    # Reed-count scored check without sourced reed count triggers re-evaluation
    log_reed = PhysicalVerificationLog.objects.create(
        workspace=ws,
        item=item,
        method=PhysicalVerificationLog.Method.MANUAL,
        passed=True,
        outcome=PhysicalVerificationLog.Outcome.PASSED,
        reed_count_measured=201,
        evaluated_tolerance_details={
            "overall_status": "PASSED",
            "checks": [{"field": "reed_count", "measured": "201", "expected": "201", "status": "PASSED"}],
        },
    )
    assert _log_used_unsourced_check(log_reed, resolve_expected_specs(item)) is True

    # Already-inconclusive ACOUSTIC_PING log does not re-trigger
    log_inc = PhysicalVerificationLog.objects.create(
        workspace=ws,
        item=item,
        method=PhysicalVerificationLog.Method.ACOUSTIC_PING,
        passed=False,
        outcome=PhysicalVerificationLog.Outcome.INCONCLUSIVE,
        evaluated_tolerance_details={"overall_status": "INCONCLUSIVE", "checks": []},
    )
    assert _log_used_unsourced_check(log_inc, resolve_expected_specs(item)) is False

    # ACOUSTIC_PING log with empty checks and PASSED outcome triggers re-evaluation
    log_ap = PhysicalVerificationLog.objects.create(
        workspace=ws,
        item=item,
        method=PhysicalVerificationLog.Method.ACOUSTIC_PING,
        passed=True,
        outcome=PhysicalVerificationLog.Outcome.PASSED,
        evaluated_tolerance_details={"overall_status": "PASSED", "checks": []},
    )
    assert _log_used_unsourced_check(log_ap, resolve_expected_specs(item)) is True

    # Deleted log in snapshot during rollback is skipped cleanly
    out_apply = StringIO()
    call_command("reevaluate_unsourced_verifications", f"--workspace={ws.id}", stdout=out_apply)
    run = CorpusRepairRun.objects.filter(
        summary_json__kind="verification_reevaluation",
        status=CorpusRepairRun.Status.APPLIED,
    ).first()
    assert run is not None
    log_reed.delete()
    out_rb = StringIO()
    call_command("reevaluate_unsourced_verifications", "--rollback", stdout=out_rb)
    assert "Rolled back run" in out_rb.getvalue()

    # Unsourced target item without matching logs is included via workspace filter
    item_t = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle Target Only",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
        ping_frequency_hz_target=Decimal("4680.00"),
    )
    out_t = StringIO()
    call_command("reevaluate_unsourced_verifications", f"--workspace={ws.id}", stdout=out_t)
    item_t.refresh_from_db()
    assert item_t.ping_frequency_hz_target is None


@pytest.mark.django_db
def test_api_inconclusive_maps_item_to_unverified(api_client, user_a):
    _user, ws, token = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
    )
    res = api_client.post(
        f"/api/v1/catalog/items/{item.id}/verifications",
        data={"method": "ACOUSTIC_PING", "passed": True, "f1_hz": "4680"},
        content_type="application/json",
        HTTP_AUTHORIZATION=f"Bearer {token}",
        HTTP_X_WORKSPACE_ID=str(ws.id),
    )
    assert res.status_code == 200
    assert res.json()["overall_status"] == "INCONCLUSIVE"
    assert res.json()["passed"] is False
    item.refresh_from_db()
    assert item.physical_auth_status == CollectionItem.PhysicalAuthStatus.UNVERIFIED
    assert item.ping_frequency_hz_target is None
