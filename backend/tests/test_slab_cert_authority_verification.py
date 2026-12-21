"""Comprehensive tests for slab-cert-authority-verification."""

from __future__ import annotations

import io
import json
from datetime import timedelta
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.cache import cache
from django.core.management import call_command
from django.utils import timezone
from PIL import Image

from apps.accounts.models import ProviderCredential
from apps.catalog.hydration import (
    apply_cert_verification_to_item,
    confirm_slab_item_certification,
    rollup_cert_population_to_static_reference,
)
from apps.catalog.models import CollectionItem
from apps.catalog.reference_models import StaticGradingReference
from apps.catalog.us_circulating import (
    apply_emerging_liberty_specs_to_item,
    normalize_us_circulating_candidate,
)
from apps.valuation import cert_authorities as ca
from apps.valuation.cert_authorities import (
    DEFAULT_CERT_AUTHORITY_REGISTRY,
    SUPPORTED_GRADER_CODES,
    CertVerificationResult,
    CertVerificationStatus,
    SanctionedFallbackAdapter,
    is_valid_authority_cert,
    reconcile_claimed_vs_authority,
    resolve_grader_token,
)
from apps.valuation.providers import lookup_cert_metadata, lookup_pcgs_cert, lookup_psa_cert
from apps.vision import services as vis_svc
from apps.vision.cache import (
    extract_public_cert_identity,
    lookup_cert_cache,
    lookup_public_cert_identity,
    store_cert_cache,
    store_cert_not_found,
)
from apps.vision.models import CertLookupCache, PublicCertIdentity


def _jpeg() -> bytes:
    img = Image.new("RGB", (80, 80), (40, 40, 40))
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_registry_covers_all_12_graders_and_unknown():
    registered = set(DEFAULT_CERT_AUTHORITY_REGISTRY.registered_services())
    for code in SUPPORTED_GRADER_CODES:
        assert code in registered
    assert DEFAULT_CERT_AUTHORITY_REGISTRY.get_adapter("UNKNOWN_SVC") is None

    res = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("UNKNOWN_SVC", "12345678")
    assert res.status == CertVerificationStatus.UNVERIFIED
    assert res.verification_url == ""

    bad = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("PCGS", "12 34/../bad")
    assert bad.status == CertVerificationStatus.UNVERIFIED
    assert not is_valid_authority_cert("ab")
    assert not is_valid_authority_cert("1234/5678")
    assert is_valid_authority_cert("8868440-170")


def test_canonical_discrepancy_and_equivalence_pairs():
    base = CertVerificationResult(
        status=CertVerificationStatus.VERIFIED,
        grading_service="NGC",
        cert_number="8868440-170",
        grade="MS 65",
        year="2026",
        denomination="$1",
        mint_mark="P",
    )
    equiv = reconcile_claimed_vs_authority(
        {"grade": "MS65", "year": "2026-P", "denomination": "Dollar", "mint_mark": "p"},
        base,
    )
    assert equiv.status == CertVerificationStatus.VERIFIED
    assert equiv.discrepancies == []

    mismatch_res = CertVerificationResult(
        status=CertVerificationStatus.VERIFIED,
        grading_service="NGC",
        cert_number="8868440-170",
        grade="MS 65",
        year="2026",
        denomination="Dollar",
        mint_mark="P",
    )
    mismatch = reconcile_claimed_vs_authority(
        {"grade": "MS 67", "denomination": "Dime", "year": "2025"},
        mismatch_res,
    )
    assert mismatch.status == CertVerificationStatus.MISMATCH
    assert {d["field"] for d in mismatch.discrepancies} == {"grade", "denomination", "year"}
    assert len(mismatch.warnings) == 3

    nf = CertVerificationResult(
        status=CertVerificationStatus.NOT_FOUND,
        grading_service="PCGS",
        cert_number="99999999",
    )
    nf_out = reconcile_claimed_vs_authority({"grade": "MS65"}, nf)
    assert len(nf_out.warnings) == 1
    assert "not found" in nf_out.warnings[0].lower()

    # Unverified left untouched
    unv = CertVerificationResult(
        status=CertVerificationStatus.UNVERIFIED,
        grading_service="NGC",
        cert_number="1234567-001",
    )
    assert reconcile_claimed_vs_authority({"grade": "MS65"}, unv).status == CertVerificationStatus.UNVERIFIED


@pytest.mark.django_db
def test_credential_resolution_precedence_and_settings(user_a, settings):
    _, ws, _ = user_a
    settings.PLATFORM_PCGS_API_TOKEN = "platform-pcgs"
    settings.PLATFORM_PSA_API_TOKEN = "platform-psa"
    settings.PLATFORM_NGC_API_TOKEN = ""

    tok, tier = resolve_grader_token("PCGS", workspace=ws, explicit_token="exp-tok")
    assert (tok, tier) == ("exp-tok", "EXPLICIT")

    tok, tier = resolve_grader_token("PCGS", workspace=ws)
    assert (tok, tier) == ("platform-pcgs", "PLATFORM")

    cred = ProviderCredential.objects.create(workspace=ws, provider=ProviderCredential.Provider.PCGS)
    cred.set_secret("byok-pcgs")
    cred.save()
    tok, tier = resolve_grader_token("PCGS", workspace=ws)
    assert (tok, tier) == ("byok-pcgs", "BYOK")

    tok, tier = resolve_grader_token("NGC", workspace=ws)
    assert (tok, tier) == (None, "NONE")

    tok, tier = resolve_grader_token("ANACS", workspace=ws)
    assert (tok, tier) == (None, "NONE")


@respx.mock
@pytest.mark.django_db
def test_pcgs_zero_price_rich_fields_and_not_found(user_a):
    cache.clear()
    _, ws_a, _ = user_a
    respx.get("https://api.pcgs.com/publicapi/coindetails/GetCoinFactsByCertNo/12345678").mock(
        return_value=httpx.Response(
            200,
            json={
                "Name": "1921 Morgan Dollar",
                "Year": "1921",
                "Denomination": "$1",
                "MintMark": "S",
                "SeriesName": "Morgan Dollars",
                "Variety": "VAM-1",
                "Grade": "UNC DETAILS",
                "Designation": "Cleaned",
                "Country": "United States",
                "Composition": "90% Silver, 10% Copper",
                "Edge": "Reeded",
                "Weight": "26.73",
                "Diameter": "38.1",
                "Mintage": "21,695,000",
                "Designer": "George T. Morgan",
                "PCGSNo": "7298",
                "Population": "150",
                "PopHigher": "12",
                "PriceGuideValue": 0,
                "Images": ["https://images.pcgs.com/trueview/12345678.jpg", {"Url": "https://images.pcgs.com/rev.jpg"}],
            },
        )
    )
    res = lookup_pcgs_cert("12345678", "pcgs-tok", workspace=ws_a)
    assert res is not None
    assert res["cert_verification_status"] == "VERIFIED"
    assert res["market_value"] is None
    assert res["is_details_grade"] is True
    assert res["series"] == "Morgan Dollars"
    assert res["variety"] == "VAM-1"
    assert res["designation"] == "Cleaned"
    assert res["population"] == 150
    assert res["population_higher"] == 12
    assert len(res["official_images"]) == 2
    assert res["catalog_numbers"] == {"PCGS": "7298"}

    # PCGS invalid request / empty fields / server message not found
    respx.get("https://api.pcgs.com/publicapi/coindetails/GetCoinFactsByCertNo/11111111").mock(
        return_value=httpx.Response(200, json={"IsValidRequest": False, "ServerMessage": "Cert not found"})
    )
    nf = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("PCGS", "11111111", explicit_token="pcgs-tok", bypass_cache=True)
    assert nf.status == CertVerificationStatus.NOT_FOUND

    respx.get("https://api.pcgs.com/publicapi/coindetails/GetCoinFactsByCertNo/22222222").mock(
        return_value=httpx.Response(200, json={"PriceGuideValue": 0})
    )
    empty = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("PCGS", "22222222", explicit_token="pcgs-tok", bypass_cache=True)
    assert empty.status == CertVerificationStatus.NOT_FOUND


@respx.mock
@pytest.mark.django_db
def test_psa_unified_caching_and_workspace_isolation(user_a, user_b):
    cache.clear()
    _, ws_a, _ = user_a
    _, ws_b, _ = user_b
    respx.get("https://api.psacard.com/publicapi/cert/GetByCertNumber/87654321").mock(
        return_value=httpx.Response(
            200,
            json={
                "PSACert": {
                    "CertNumber": "87654321",
                    "Subject": "Charizard",
                    "Brand": "Pokemon Base Set",
                    "Year": "1999",
                    "CardNumber": "4",
                    "GradeDescription": "GEM MT 10",
                    "SpecID": 444,
                    "TotalPopulation": 500,
                    "PopulationHigher": 0,
                    "LabelType": "Lighthouse",
                    "Qualifier": "OC",
                }
            },
        )
    )
    res_a = lookup_psa_cert("87654321", "psa-tok", workspace=ws_a)
    assert res_a is not None
    assert CertLookupCache.objects.filter(workspace=ws_a, grading_service="PSA", cert_number="87654321").exists()
    pub = PublicCertIdentity.objects.get(grading_service="PSA", cert_number="87654321")
    assert pub.population == 500
    assert pub.population_higher == 0
    assert pub.series == "Pokemon Base Set"
    assert pub.verification_status == "VERIFIED"

    # Workspace B reads shared identity without workspace A private cache
    cached_b = lookup_cert_cache("PSA", "87654321", workspace=ws_b)
    assert cached_b is not None
    assert cached_b["grade"] == "GEM MT 10"
    assert "market_value" not in cached_b
    assert "raw" not in cached_b

    # Workspace price isolation check
    store_cert_cache(
        "PCGS",
        "55667788",
        {"market_value": "999.00", "grade": "MS 65", "title": "Peace Dollar", "raw": {"PriceGuideValue": 999}},
        workspace=ws_a,
    )
    other = lookup_cert_cache("PCGS", "55667788", workspace=ws_b)
    assert other is not None
    assert other["title"] == "Peace Dollar"
    assert "market_value" not in other
    assert "999" not in json.dumps(other)


@respx.mock
@pytest.mark.django_db
def test_ngc_token_and_no_token_plus_sanctioned_fallback(user_a, settings):
    cache.clear()
    _, ws, _ = user_a
    # Without token -> UNVERIFIED + static URL
    settings.PLATFORM_NGC_API_TOKEN = ""
    res_no_tok = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("NGC", "8868440-170", workspace=ws)
    assert res_no_tok.status == CertVerificationStatus.UNVERIFIED
    assert "ngccoin.com/certlookup/8868440-170" in res_no_tok.verification_url
    assert PublicCertIdentity.objects.filter(grading_service="NGC", cert_number="8868440-170").count() == 0

    # With platform token -> VERIFIED
    settings.PLATFORM_NGC_API_TOKEN = "ngc-plat-tok"
    respx.get("https://api.ngccoin.com/v1/cert/8868440-170").mock(
        return_value=httpx.Response(
            200,
            json={
                "title": "2026 President Donald J. Trump $1",
                "year": "2026",
                "denomination": "$1",
                "grade": "MS 65",
                "series": "Semiquincentennial",
                "country": "United States",
                "population": 42,
                "population_higher": 5,
                "catalog_numbers": {"NGC": "8868440"},
            },
        )
    )
    res_tok = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("NGC", "8868440-170", workspace=ws)
    assert res_tok.status == CertVerificationStatus.VERIFIED
    assert res_tok.title == "2026 President Donald J. Trump $1"
    assert res_tok.population == 42

    # NGC 404 & empty
    respx.get("https://api.ngccoin.com/v1/cert/9999999-001").mock(return_value=httpx.Response(404))
    assert DEFAULT_CERT_AUTHORITY_REGISTRY.verify("NGC", "9999999-001", workspace=ws).status == CertVerificationStatus.NOT_FOUND

    respx.get("https://api.ngccoin.com/v1/cert/9999999-002").mock(return_value=httpx.Response(200, json={}))
    assert DEFAULT_CERT_AUTHORITY_REGISTRY.verify("NGC", "9999999-002", workspace=ws).status == CertVerificationStatus.NOT_FOUND

    # NGC blocked 403/CAPTCHA
    respx.get("https://api.ngccoin.com/v1/cert/9999999-003").mock(return_value=httpx.Response(403, text="Access Denied"))
    assert DEFAULT_CERT_AUTHORITY_REGISTRY.verify("NGC", "9999999-003", workspace=ws).status == CertVerificationStatus.UNVERIFIED

    # Fallback adapter with public endpoint
    pub_adapter = SanctionedFallbackAdapter(
        "CACG",
        frozenset({"api.cacgrading.com"}),
        public_endpoint_template="https://api.cacgrading.com/v1/cert/{cert}",
    )
    respx.get("https://api.cacgrading.com/v1/cert/12345678").mock(
        return_value=httpx.Response(200, json={"grade": "MS 64", "title": "1921 Morgan Dollar", "year": "1921"})
    )
    assert pub_adapter.verify("CACG", "12345678").status == CertVerificationStatus.VERIFIED
    respx.get("https://api.cacgrading.com/v1/cert/12345679").mock(return_value=httpx.Response(404))
    assert pub_adapter.verify("CACG", "12345679").status == CertVerificationStatus.NOT_FOUND
    respx.get("https://api.cacgrading.com/v1/cert/12345680").mock(return_value=httpx.Response(200, json={}))
    assert pub_adapter.verify("CACG", "12345680").status == CertVerificationStatus.NOT_FOUND
    respx.get("https://api.cacgrading.com/v1/cert/12345681").mock(return_value=httpx.Response(200, text="cf-browser-verification captcha"))
    assert pub_adapter.verify("CACG", "12345681").status == CertVerificationStatus.UNVERIFIED

    # Fallback without endpoint
    no_ep = SanctionedFallbackAdapter("ANACS", frozenset({"www.anacs.com"}))
    assert no_ep.verify("ANACS", "12345678").status == CertVerificationStatus.UNVERIFIED


@respx.mock
def test_safe_authority_get_guards():
    cache.clear()
    allowed = frozenset({"api.pcgs.com"})
    # Disallowed host & http scheme
    assert ca._safe_authority_get("http://api.pcgs.com/x", allowed_hosts=allowed, provider_name="t")[0] == "DISALLOWED_HOST"
    assert ca._safe_authority_get("https://evil.example/x", allowed_hosts=allowed, provider_name="t")[0] == "DISALLOWED_HOST"

    # Disallowed redirect & allowed unfollowed redirect
    respx.get("https://api.pcgs.com/r1").mock(return_value=httpx.Response(302, headers={"location": "https://evil.example/steal"}))
    assert ca._safe_authority_get("https://api.pcgs.com/r1", allowed_hosts=allowed, provider_name="t")[0] == "BLOCKED_REDIRECT"
    respx.get("https://api.pcgs.com/r2").mock(return_value=httpx.Response(302, headers={"location": "https://api.pcgs.com/next"}))
    assert ca._safe_authority_get("https://api.pcgs.com/r2", allowed_hosts=allowed, provider_name="t")[0] == "REDIRECT_UNFOLLOWED"

    # 429, 500, 204, non-JSON, non-dict JSON, open circuit breaker
    respx.get("https://api.pcgs.com/429").mock(return_value=httpx.Response(429))
    assert ca._safe_authority_get("https://api.pcgs.com/429", allowed_hosts=allowed, provider_name="t")[0] == "BLOCKED"
    respx.get("https://api.pcgs.com/500").mock(return_value=httpx.Response(500))
    assert ca._safe_authority_get("https://api.pcgs.com/500", allowed_hosts=allowed, provider_name="t")[0] == "ERROR"
    respx.get("https://api.pcgs.com/204").mock(return_value=httpx.Response(204))
    assert ca._safe_authority_get("https://api.pcgs.com/204", allowed_hosts=allowed, provider_name="t")[0] == "UNEXPECTED"
    respx.get("https://api.pcgs.com/badjson").mock(return_value=httpx.Response(200, text="not-json"))
    assert ca._safe_authority_get("https://api.pcgs.com/badjson", allowed_hosts=allowed, provider_name="t")[0] == "ERROR"
    respx.get("https://api.pcgs.com/listjson").mock(return_value=httpx.Response(200, json=[1, 2]))
    assert ca._safe_authority_get("https://api.pcgs.com/listjson", allowed_hosts=allowed, provider_name="t")[0] == "ERROR"

    with patch("apps.valuation.providers.resilient_get", return_value=None):
        assert ca._safe_authority_get("https://api.pcgs.com/cb", allowed_hosts=allowed, provider_name="t")[0] == "CIRCUIT_OPEN"

    # Helper parsing edge cases
    assert ca._to_int("bad") is None
    assert ca._to_decimal("bad") is None
    assert ca._extract_images({"Images": ["http://insecure.example/x.jpg", "https://ok.example/a.jpg", {"url": "https://ok.example/b.jpg"}], "TrueView": "https://ok.example/tv.jpg"}) == [
        "https://ok.example/a.jpg",
        "https://ok.example/b.jpg",
        "https://ok.example/tv.jpg",
    ]


@pytest.mark.django_db
def test_cache_status_aware_ttls_and_unverified_skipped(user_a):
    cache.clear()
    _, ws, _ = user_a
    # UNVERIFIED never written
    assert extract_public_cert_identity({"verification_status": "UNVERIFIED", "title": "X"}) is None
    store_cert_cache("PCGS", "77777777", {"cert_verification_status": "UNVERIFIED", "title": "X"}, workspace=ws)
    assert CertLookupCache.objects.filter(cert_number="77777777").count() == 0
    assert PublicCertIdentity.objects.filter(cert_number="77777777").count() == 0

    # NOT_FOUND uses ~24h TTL
    store_cert_not_found("PCGS", "66666666", source="PCGS_API", verification_url="https://www.pcgs.com/cert/66666666")
    row = PublicCertIdentity.objects.get(grading_service="PCGS", cert_number="66666666")
    remaining = row.expires_at - timezone.now()
    assert timedelta(hours=23) < remaining <= timedelta(hours=24, minutes=1)
    assert row.verification_status == "NOT_FOUND"
    assert lookup_public_cert_identity("PCGS", "66666666")["verification_status"] == "NOT_FOUND"

    # Registry returns cached NOT_FOUND without HTTP
    nf_res = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("PCGS", "66666666", workspace=ws)
    assert nf_res.status == CertVerificationStatus.NOT_FOUND


@pytest.mark.django_db
def test_stage_b_confirmation_overrides_trump_slab_and_protects_normalizer(user_a, monkeypatch):
    cache.clear()
    _, ws, _ = user_a

    # Vision misidentifies Trump $1 NGC slab as 2026 Emerging Liberty Dime
    monkeypatch.setattr(vis_svc, "extract_text_from_images", lambda *a, **k: "")
    monkeypatch.setattr(vis_svc, "_get_secret", lambda _ws, prov: "g-key" if prov == ProviderCredential.Provider.GEMINI else "")
    monkeypatch.setattr(
        vis_svc,
        "_call_gemini_vision",
        lambda *a, **k: {
            "parsed": {
                "category": "SLAB",
                "title": "2026 Emerging Liberty Dime",
                "year": "2026",
                "denomination": "10 Cents",
                "grading_service": "NGC",
                "cert_number": "8868440-170",
                "grade": "MS 65",
                "ai_confidence": 0.9,
            },
            "raw": {},
        },
    )

    def _mock_lookup(service, cert, **kwargs):
        return {
            "source": "NGC",
            "grading_service": "NGC",
            "cert_number": cert,
            "cert_verification_status": "MISMATCH",
            "cert_verification_source": "NGC",
            "cert_verification_url": "https://www.ngccoin.com/certlookup/8868440-170/",
            "verification_url": "https://www.ngccoin.com/certlookup/8868440-170/",
            "title": "2026 President Donald J. Trump $1",
            "year": "2026",
            "denomination": "$1",
            "grade": "MS 65",
            "population": 42,
            "warnings": ["Cert mismatch on denomination: claimed '10 Cents', NGC reports '$1'."],
            "discrepancies": [{"field": "denomination", "claimed": "10 Cents", "authoritative": "$1"}],
            "specs": {},
            "raw": {},
        }

    monkeypatch.setattr("apps.valuation.providers.lookup_cert_metadata", _mock_lookup)
    res = vis_svc.identify_images([(_jpeg(), "image/jpeg")], ws)
    assert res["provider_used"] == "GEMINI"
    assert res["cert_verification_status"] == "MISMATCH"
    assert res["candidate"]["title"] == "2026 President Donald J. Trump $1"
    assert res["candidate"]["denomination"] == "$1"
    assert res["candidate"]["cert_verified"] is True
    assert res["candidate"]["population"] == 42
    assert len(res["cert_warnings"]) == 1

    # Verified slab protected against heuristic normalizer
    normed = normalize_us_circulating_candidate(dict(res["candidate"]))
    assert normed["title"] == "2026 President Donald J. Trump $1"

    # Stage B NOT_FOUND, timeout/budget skip, and exception paths
    cand_nf = {"title": "Mystery Slab", "grading_service": "NGC", "cert_number": "1234567-001"}
    with patch(
        "apps.valuation.providers.lookup_cert_metadata",
        return_value={
            "cert_verification_status": "NOT_FOUND",
            "cert_verification_source": "NGC",
            "cert_verification_url": "https://www.ngccoin.com/certlookup/1234567-001/",
            "warnings": ["not found"],
        },
    ):
        out_nf = vis_svc._confirm_slab_candidate_with_authority(cand_nf, workspace=ws, deadline=vis_svc.time.monotonic() + 20.0)
        assert out_nf["cert_verification_status"] == "NOT_FOUND"
        assert out_nf["cert_warnings"] == ["not found"]

    cand_low_budget = {"title": "Low Budget Slab", "grading_service": "NGC", "cert_number": "1234567-002"}
    out_lb = vis_svc._confirm_slab_candidate_with_authority(cand_low_budget, workspace=ws, deadline=vis_svc.time.monotonic() + 2.0)
    assert out_lb["cert_verification_status"] == "UNVERIFIED"
    assert "ngccoin.com" in out_lb["cert_verification_url"]

    cand_err = {"title": "Err Slab", "grading_service": "NGC", "cert_number": "1234567-003"}
    with patch("apps.valuation.providers.lookup_cert_metadata", side_effect=RuntimeError("boom")):
        out_err = vis_svc._confirm_slab_candidate_with_authority(cand_err, workspace=ws, deadline=vis_svc.time.monotonic() + 20.0)
        assert out_err["cert_verification_status"] == "UNVERIFIED"


@pytest.mark.django_db
def test_save_roundtrip_stage_c_user_lock_pop_rollup_and_backfill(api_client, user_a, monkeypatch):
    cache.clear()
    _, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # 1. Create & round-trip verification metadata
    resp = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "2026 President Donald J. Trump $1",
                "category": "SLAB",
                "grading_service": "NGC",
                "cert_number": "8868440-170",
                "grade": "MS 65",
                "cert_verification_status": "VERIFIED",
                "cert_verification_source": "NGC",
                "cert_verification_url": "https://www.ngccoin.com/certlookup/8868440-170/",
                "attributes": {"population": 42, "population_higher": 5, "cert_warnings": []},
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 201, resp.content
    body = resp.json()
    assert body["cert_verification_status"] == "VERIFIED"
    assert body["cert_verification_source"] == "NGC"
    assert body["cert_verified_at"] is not None
    assert body["cert_population"] == 42
    assert body["cert_population_higher"] == 5

    # Verified slab protected from apply_emerging_liberty_specs_to_item
    verified_item = CollectionItem.objects.get(id=body["id"])
    assert apply_emerging_liberty_specs_to_item(verified_item) is False

    # 2. USER lock preserved on mismatch + StaticGradingReference pop rollup
    user_item = CollectionItem.objects.create(
        workspace=ws,
        title="1921 Morgan Dollar",
        category="SLAB",
        grading_service="PCGS",
        cert_number="44556677",
        grade="MS 67",
        specs_provenance={"grade": "USER"},
    )
    res_dict = {
        "cert_verification_status": "VERIFIED",
        "cert_verification_source": "PCGS",
        "cert_verification_url": "https://www.pcgs.com/cert/44556677",
        "title": "1921 Morgan Dollar",
        "grade": "MS 65",
        "year": "1921",
        "population": 120,
        "population_higher": 8,
        "catalog_numbers": {"PCGS": "7296"},
        "specs": {"designation": "PL"},
    }
    apply_cert_verification_to_item(user_item, res_dict, save=True)
    user_item.refresh_from_db()
    assert user_item.grade == "MS 67"  # USER lock preserved
    assert user_item.cert_verification_status == "MISMATCH"
    assert any("USER-locked grade" in w for w in user_item.attributes["cert_warnings"])
    assert user_item.attributes["population"] == 120
    assert user_item.attributes["designation"] == "PL"

    pop_ref = StaticGradingReference.objects.get(ref_key="pop_pcgs_44556677")
    assert pop_ref.total_population == 120
    assert pop_ref.population_higher == 8
    # Non-destructive update: None population_higher does not clear existing 8
    assert rollup_cert_population_to_static_reference("PCGS", "44556677", population=125, population_higher=None) is True
    pop_ref.refresh_from_db()
    assert pop_ref.total_population == 125
    assert pop_ref.population_higher == 8
    assert rollup_cert_population_to_static_reference("PCGS", "44556677", population=None) is False
    assert rollup_cert_population_to_static_reference("PCGS", "44556677", population=-1) is False

    # 3. Backfill command confirms unverified slab non-blockingly
    unv_item = CollectionItem.objects.create(
        workspace=ws,
        title="Unverified Slab",
        category="SLAB",
        grading_service="PCGS",
        cert_number="33445566",
        grade="",
    )
    monkeypatch.setattr(
        "apps.valuation.providers.lookup_cert_metadata",
        lambda svc, cert, **kw: {
            "cert_verification_status": "VERIFIED",
            "cert_verification_source": "PCGS",
            "cert_verification_url": f"https://www.pcgs.com/cert/{cert}",
            "title": "1881-S Morgan Dollar",
            "grade": "MS 65",
            "year": "1881",
            "mint_mark": "S",
        },
    )
    call_command("hydrate_collection_items", workspace_id=str(ws.id))
    unv_item.refresh_from_db()
    assert unv_item.cert_verification_status == "VERIFIED"
    assert unv_item.grade == "MS 65"
    # Fresh verified slab skipped by confirm_slab_item_certification
    assert confirm_slab_item_certification(unv_item, ws, save=False)["updated_fields"] == []


@respx.mock
@pytest.mark.django_db
def test_branch_closure_across_authority_cache_hydration_and_pipeline(api_client, user_a, monkeypatch):
    cache.clear()
    _, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # cert_authorities remaining lines: PCGS/PSA no token, PSA 404, non-https/non-dict image, require_price cache miss
    assert ca.PCGSAdapter().verify("PCGS", "12345678", token=None).status == CertVerificationStatus.UNVERIFIED
    assert ca.PSAAdapter().verify("PSA", "12345678", token=None).status == CertVerificationStatus.UNVERIFIED
    respx.get("https://api.psacard.com/publicapi/cert/GetByCertNumber/40440440").mock(return_value=httpx.Response(404))
    assert ca.PSAAdapter().verify("PSA", "40440440", token="psa-tok").status == CertVerificationStatus.NOT_FOUND
    respx.get("https://api.pcgs.com/publicapi/coindetails/GetCoinFactsByCertNo/40440441").mock(
        return_value=httpx.Response(200, json={"PriceGuideValue": -5, "PCGSNo": "100"})
    )
    neg_res = ca.PCGSAdapter().verify("PCGS", "40440441", token="pcgs-tok")
    assert neg_res.status == CertVerificationStatus.VERIFIED and neg_res.market_value is None
    assert ca._extract_images({"Images": [123, {"Url": "http://bad.example/x.jpg"}]}) == []

    # require_price=True bypasses non-price public identity cache
    store_cert_cache("PCGS", "90909090", {"grade": "MS 65", "title": "Price Test"}, workspace=None)
    respx.get("https://api.pcgs.com/publicapi/coindetails/GetCoinFactsByCertNo/90909090").mock(
        return_value=httpx.Response(200, json={"Name": "Price Test", "Grade": "MS 65", "PriceGuideValue": "120.00"})
    )
    with patch("apps.valuation.cert_authorities.resolve_grader_token", return_value=("pcgs-tok", "BYOK")):
        priced = DEFAULT_CERT_AUTHORITY_REGISTRY.verify("PCGS", "90909090", workspace=ws, require_price=True)
        assert priced.market_value is not None

    # cache.py edge branches: invalid JSON/non-dict, store_cert_not_found empty/exceptions, lookup_public exception
    assert extract_public_cert_identity("not-a-dict") is None  # type: ignore[arg-type]
    store_cert_not_found("", "12345678")
    with (
        patch("apps.vision.models.PublicCertIdentity.objects.update_or_create", side_effect=RuntimeError("db")),
        patch("apps.vision.cache.cache.set", side_effect=RuntimeError("redis")),
    ):
        store_cert_not_found("PCGS", "12349999", source="PCGS")
        assert lookup_public_cert_identity("PCGS", "12349999") is None
    with patch("apps.vision.models.PublicCertIdentity.objects.update_or_create", side_effect=RuntimeError("db")):
        store_cert_cache("PCGS", "12348888", {"grade": "MS 65", "title": "DB Fail Test"}, workspace=ws)
    store_cert_not_found("PCGS", "12347777", source="PCGS")
    assert lookup_public_cert_identity("PCGS", "12347777")["verification_status"] == "NOT_FOUND"

    # hydration.py branches: rollup_cert_population_to_static_reference
    assert rollup_cert_population_to_static_reference("PCGS", "1234", population="bad") is False
    assert rollup_cert_population_to_static_reference("PCGS", "1234", population=5, population_higher="bad") is True
    assert rollup_cert_population_to_static_reference("PCGS", "1234", population=5, population_higher=2, grade="MS 65", catalog_ref_key="7296") is True
    StaticGradingReference.objects.filter(ref_key="pop_pcgs_1234").update(catalog_ref_key="")
    assert rollup_cert_population_to_static_reference("PCGS", "1234", population=5, population_higher=2, grade="MS 65", catalog_ref_key="7296") is True
    assert rollup_cert_population_to_static_reference("PCGS", "1234", population=5, population_higher=2, grade="MS 65", catalog_ref_key="7296") is False

    # hydration.py branches: apply_cert_verification_to_item
    item = CollectionItem.objects.create(
        workspace=ws,
        title="Morgan Dollar",
        category="SLAB",
        grading_service="PCGS",
        cert_number="50505050",
        grade="MS 65",
        specs_provenance={"grade": "USER", "year": "USER"},
        year="1921",
    )
    assert apply_cert_verification_to_item(item, None)["updated_fields"] == []
    # Inferred VERIFIED without explicit cert_verification_status + matching USER lock (no mismatch)
    out_inf = apply_cert_verification_to_item(
        item,
        {
            "title": "1921 Morgan Dollar",
            "grade": "MS65",
            "year": "1921-S",
            "mintage": "1000000",
            "diameter_mm": "38.10",
            "gross_weight_grams": "26.73",
            "catalog_numbers": {"PCGS": "7296"},
        },
        save=False,
    )
    assert out_inf["status"] == "VERIFIED"
    assert item.mintage == 1000000
    assert str(item.diameter_mm) == "38.10"
    # Inferred UNVERIFIED preserves existing VERIFIED status
    assert apply_cert_verification_to_item(item, {"verification_url": "https://www.pcgs.com/cert/50505050"})["status"] == "VERIFIED"
    # Explicit UNVERIFIED sets UNVERIFIED when previously blank
    blank_item = CollectionItem.objects.create(workspace=ws, title="Blank", category="SLAB", grading_service="NGC", cert_number="1234567-009")
    assert apply_cert_verification_to_item(blank_item, {"cert_verification_status": "UNVERIFIED", "verification_url": "https://www.ngccoin.com/certlookup/1234567-009/"})["status"] == "UNVERIFIED"
    # Non-slab skip in confirm_slab_item_certification
    raw_item = CollectionItem.objects.create(workspace=ws, title="Raw Coin", category="COIN")
    assert confirm_slab_item_certification(raw_item, ws)["updated_fields"] == []
    # Backfill command survives cert exception
    with patch(
        "apps.catalog.management.commands.hydrate_collection_items.confirm_slab_item_certification",
        side_effect=RuntimeError("boom"),
    ):
        call_command("hydrate_collection_items", workspace_id=str(ws.id))

    # Stage A NOT_FOUND cache hit & live NOT_FOUND/UNVERIFIED & Stage B stage_a_checked/None/legacy dict
    store_cert_not_found("NGC", "2222222-001", source="NGC", verification_url="https://www.ngccoin.com/certlookup/2222222-001/")
    checked: set[tuple[str, str]] = set()
    hints_nf = {"grading_service": "NGC", "cert_number": "2222222-001"}
    assert vis_svc._try_live_cert_identification(
        workspace=ws,
        hints=hints_nf,
        images=[(_jpeg(), "image/jpeg")],
        barcode_hint=None,
        intake_mode="camera",
        deadline=vis_svc.time.monotonic() + 30.0,
        stage_a_checked=checked,
    ) is None
    assert ("NGC", "2222222-001") in checked
    assert hints_nf["cert_verification_status"] == "NOT_FOUND"

    # Stage A live NOT_FOUND
    with patch(
        "apps.valuation.providers.lookup_cert_metadata",
        return_value={"cert_verification_status": "NOT_FOUND", "verification_url": "https://www.ngccoin.com/certlookup/3333333-001/"},
    ):
        hints_live_nf = {"grading_service": "NGC", "cert_number": "3333333-001"}
        assert vis_svc._try_live_cert_identification(
            workspace=ws,
            hints=hints_live_nf,
            images=[(_jpeg(), "image/jpeg")],
            barcode_hint=None,
            intake_mode="camera",
            deadline=vis_svc.time.monotonic() + 30.0,
        ) is None
        assert hints_live_nf["cert_verification_status"] == "NOT_FOUND"

    # Stage B skipped when stage_a_checked contains cert
    c_checked = {"title": "Checked", "grading_service": "NGC", "cert_number": "2222222-001"}
    assert vis_svc._confirm_slab_candidate_with_authority(
        c_checked, workspace=ws, deadline=vis_svc.time.monotonic() + 30.0, stage_a_checked=checked
    )["cert_verification_status"] == "UNVERIFIED"
    # Stage B returns None lookup
    with patch("apps.valuation.providers.lookup_cert_metadata", return_value=None):
        assert vis_svc._confirm_slab_candidate_with_authority(
            {"title": "None", "grading_service": "NGC", "cert_number": "4444444-001"},
            workspace=ws,
            deadline=vis_svc.time.monotonic() + 30.0,
        )["cert_verification_status"] == "UNVERIFIED"
    # Stage B legacy dict without explicit cert_verification_status
    with patch(
        "apps.valuation.providers.lookup_cert_metadata",
        return_value={"grade": "MS 64", "title": "1921 Morgan Dollar", "year": "1921", "is_details_grade": True, "catalog_numbers": {"NGC": "123"}},
    ):
        c_leg = vis_svc._confirm_slab_candidate_with_authority(
            {"title": "Guess", "grading_service": "NGC", "cert_number": "5555555-001"},
            workspace=ws,
            deadline=vis_svc.time.monotonic() + 30.0,
        )
        assert c_leg["cert_verified"] is True
        assert c_leg["is_details_grade"] is True

    # _normalize_candidate and _enrich_candidate_from_catalog with cert_verified=True
    n_cand = vis_svc._normalize_candidate(
        {
            "title": "2026 President Donald J. Trump $1",
            "category": "SLAB",
            "cert_verified": True,
            "cert_verification_status": "VERIFIED",
            "grading_service": "NGC",
            "cert_number": "8868440-170",
        }
    )
    assert n_cand["cert_verified"] is True
    assert vis_svc._enrich_candidate_from_catalog(n_cand, ws)["title"] == "2026 President Donald J. Trump $1"

    # API ItemIn invalid cert_verification_status & non-digit population
    resp = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "Invalid Status Slab",
                "category": "SLAB",
                "cert_verification_status": "BOGUS",
                "attributes": {"population": "n/a", "population_higher": "n/a"},
                "auto_appraise": False,
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert resp.status_code == 201
    rbody = resp.json()
    assert rbody["cert_verification_status"] == ""
    assert rbody["cert_population"] is None
    assert rbody["cert_population_higher"] is None

    # lookup_cert_metadata with explicit NGC token
    respx.get("https://api.ngccoin.com/v1/cert/7777777-001").mock(
        return_value=httpx.Response(200, json={"title": "Test NGC", "grade": "MS 66", "year": "2026"})
    )
    ngc_meta = lookup_cert_metadata("NGC", "7777777-001", ngc_token="ngc-tok")
    assert ngc_meta is not None and ngc_meta["cert_verification_status"] == "VERIFIED"
