"""Tests for physical authentication summary columns, dual SG math, evaluator override, unified ping table, and zero N+1."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path

import pytest

from apps.catalog.models import CollectionItem
from apps.catalog.reference_data.authentication import (
    PING_FREQUENCIES_HZ,
    get_physical_profile_for_item,
)
from apps.verification.evaluator import (
    compute_specific_gravity,
    evaluate_physical_verification,
)
from apps.verification.models import PhysicalVerificationLog

ROOT = Path(__file__).resolve().parents[2]


def _h(token: str, ws=None) -> dict[str, str]:
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def test_unified_ping_table_matches_across_backend_web_and_mobile():
    canon = json.loads((ROOT / "data/corpus/acoustic_ping_profiles.json").read_text())
    be = json.loads((ROOT / "backend/apps/catalog/reference_data/acoustic_ping_profiles.json").read_text())
    web = json.loads((ROOT / "frontend/src/data/acousticPingProfiles.json").read_text())
    mob = json.loads((ROOT / "mobile/src/data/acousticPingProfiles.json").read_text())
    assert canon == be == web == mob

    morgan = PING_FREQUENCIES_HZ["MORGAN_SILVER_DOLLAR"]
    assert (morgan["f1_hz"], morgan["f2_hz"], morgan["f3_hz"]) == (None, None, None)
    assert morgan["measurement_source"] is None
    assert morgan["measured_at"] is None
    assert morgan["reed_count"] is None
    assert morgan["reed_source"] is None
    assert morgan["sg_target"] == 10.31
    assert morgan["sg_tolerance"] == 0.12

    # Unsourced profiles must keep frequencies and reed counts cleared
    for row in canon["profiles"]:
        assert row["measurement_source"] is None
        assert row["f1_hz"] is None
        assert row["f2_hz"] is None
        assert row["f3_hz"] is None
        assert row["reed_count"] is None


def test_chinese_panda_2016_transition_weight():
    pre = get_physical_profile_for_item("2015 Chinese Silver Panda", "Chinese Panda", "2015")
    post = get_physical_profile_for_item("2020 Chinese Silver Panda", "Chinese Panda", "2020")
    assert pre is not None and pre["weight_g"] == 31.103
    assert post is not None and post["weight_g"] == 30.0


def test_dual_specific_gravity_calculator():
    assert compute_specific_gravity(None, None) is None
    assert compute_specific_gravity("31.10", "2.96", "TARED_WATER_CUP") == Decimal("10.5068")
    assert compute_specific_gravity("31.10", "28.14", "SUSPENDED_WEIGHT") == Decimal("10.5068")
    with pytest.raises(ValueError):
        compute_specific_gravity("31.10", "0", "TARED_WATER_CUP")
    with pytest.raises(ValueError):
        compute_specific_gravity("31.10", "32.00", "SUSPENDED_WEIGHT")
    with pytest.raises(ValueError):
        compute_specific_gravity("31.10", "2.96", "BOGUS")


@pytest.mark.django_db
def test_server_side_evaluator_overrides_optimistic_pass_and_syncs_summary(
    api_client, user_a, django_assert_num_queries
):
    _user, ws, token = user_a
    headers = _h(token, ws.id)

    morgan = CollectionItem.objects.create(
        workspace=ws,
        title="1893-S Morgan Silver Dollar",
        series="Morgan Dollar",
        year="1893",
        category="COIN",
        metal_type="SILVER",
    )
    ase = CollectionItem.objects.create(
        workspace=ws,
        title="2024 American Silver Eagle",
        series="American Silver Eagle",
        year="2024",
        category="COIN",
        metal_type="SILVER",
    )

    # Specs endpoint
    specs_res = api_client.get(f"/api/v1/catalog/items/{morgan.id}/verification-specs", **headers)
    assert specs_res.status_code == 200
    assert specs_res.json()["specific_gravity_target"] == "10.31"
    assert specs_res.json()["counterfeit_alert"] is not None

    # Client sends optimistic passed=True with bad weight 22.10g -> server MUST override to FAILED
    bad_res = api_client.post(
        f"/api/v1/catalog/items/{morgan.id}/verifications",
        data={
            "method": "SPECIFIC_GRAVITY",
            "passed": True,
            "measured_weight_g": "22.10",
            "dry_weight_g": "31.10",
            "wet_weight_g": "3.50",
            "sg_method": "TARED_WATER_CUP",
            "magnetic_response": "STRONGLY_MAGNETIC",
        },
        content_type="application/json",
        **headers,
    )
    assert bad_res.status_code == 200
    bad_body = bad_res.json()
    assert bad_body["passed"] is False
    assert bad_body["overall_status"] == "FAILED"
    morgan.refresh_from_db()
    assert morgan.physical_auth_status == CollectionItem.PhysicalAuthStatus.FAILED
    assert morgan.magnetic_response == CollectionItem.MagneticResponse.STRONGLY_MAGNETIC

    # Valid ASE tared cup SG passes
    ok_res = api_client.post(
        f"/api/v1/catalog/items/{ase.id}/verifications",
        data={
            "method": "SPECIFIC_GRAVITY",
            "passed": True,
            "measured_weight_g": "31.10",
            "dry_weight_g": "31.10",
            "wet_weight_g": "2.96",
            "sg_method": "TARED_WATER_CUP",
            "magnetic_response": "DIAMAGNETIC_SLIDE",
            "reed_count_measured": 201,
            "f1_hz": "4685",
        },
        content_type="application/json",
        **headers,
    )
    assert ok_res.status_code == 200
    assert ok_res.json()["overall_status"] == "PASSED"
    ase.refresh_from_db()
    assert ase.physical_auth_status == CollectionItem.PhysicalAuthStatus.PASSED

    # Filter & sort in SQL
    assert len(api_client.get("/api/v1/catalog/items?physical_auth_status=FAILED", **headers).json()) == 1
    assert len(api_client.get("/api/v1/catalog/items?magnetic_response=DIAMAGNETIC_SLIDE", **headers).json()) == 1
    sorted_res = api_client.get("/api/v1/catalog/items?sort=-last_verified_at", **headers)
    assert sorted_res.status_code == 200
    assert len(sorted_res.json()) == 2

    # Indexes exist on PhysicalVerificationLog & CollectionItem
    item_idx = {i.name for i in CollectionItem._meta.indexes}
    ver_idx = {i.name for i in PhysicalVerificationLog._meta.indexes}
    assert {"cat_item_ws_phys_auth_idx", "cat_item_ws_last_ver_idx", "cat_item_ws_mag_resp_idx"} <= item_idx
    assert {"ver_log_item_passed_idx", "ver_log_ws_created_idx"} <= ver_idx

    # Zero N+1 PhysicalVerificationLog queries in list_items (add 5 more items -> same query count!)
    for idx in range(5):
        CollectionItem.objects.create(workspace=ws, title=f"Bulk Coin {idx}", category="COIN")
    # Warm up auth/session, measure list_items SQL statements contain zero physicalverificationlog hits
    from django.db import connection
    from django.test.utils import CaptureQueriesContext

    with CaptureQueriesContext(connection) as ctx:
        r_list = api_client.get("/api/v1/catalog/items?limit=50", **headers)
        assert r_list.status_code == 200
        assert len(r_list.json()) == 7
    ver_queries = [q["sql"] for q in ctx.captured_queries if "physicalverificationlog" in q["sql"].lower()]
    assert ver_queries == []


def test_evaluator_warning_and_steel_cent_cases(user_a):
    _user, ws, _token = user_a
    steel = CollectionItem.objects.create(workspace=ws, title="1943 Steel Lincoln Cent", year="1943")
    res_steel = evaluate_physical_verification(steel, {"magnetic_response": "STRONGLY_MAGNETIC"})
    assert res_steel["overall_status"] == "PASSED"

    ase = CollectionItem.objects.create(workspace=ws, title="2024 American Silver Eagle", year="2024")
    # 31.103 ± 0.15 -> diff 0.18 falls inside 1.5x (0.225) warning band
    res_warn = evaluate_physical_verification(ase, {"measured_weight_g": "30.92"})
    assert res_warn["overall_status"] == "WARNING"
