import io
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.management import call_command
from django.test import override_settings
from django.utils import timezone
from ninja.errors import HttpError
from PIL import Image

from apps.accounts.models import (
    DedicatedServerInstance,
    WorkspaceInvitation,
    validate_dedicated_subdomain,
    validate_dedicated_url,
    validate_ollama_url,
)
from apps.accounts.totp import verify_totp_code
from apps.catalog.auto_sort import taxonomy_segments_for_sort, taxonomy_segments_from_candidate
from apps.catalog.models import CollectionItem
from apps.catalog.tasks import appraise_csv_batch_task
from apps.valuation.models import AppraisalJob, SpotPriceSnapshot
from apps.valuation.services import refresh_spot_prices, start_appraisal_job
from apps.valuation.tasks import (
    appraise_item_task,
    process_deferred_ai_enrichment_task,
    reappraise_stale_items_task,
    recover_orphaned_appraisal_jobs_task,
    refresh_spot_prices_task,
)
from apps.vision.cache import lookup_cert_cache, lookup_image_cache
from apps.vision.models import ImageIdentificationCache


def _jpeg(color=(100, 120, 140)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", (32, 32), color=color).save(buf, format="JPEG")
    return buf.getvalue()


@pytest.mark.django_db
def test_auto_sort_and_backfill_command_branches(user_a):
    _, ws, _ = user_a

    # PAPER with unknown country -> (MAIN_PAPER,) (line 346)
    paper = CollectionItem(workspace=ws, category="PAPER", title="Blank Note")
    assert taxonomy_segments_for_sort(paper, "PAPER", "Uncategorized") == ("Paper Currency",)

    # CARD with team attribute (line 367)
    card = CollectionItem(
        workspace=ws,
        category="CARD",
        title="Rookie",
        year="1999",
        attributes={"team": "Bulls"},
    )
    assert "Bulls" in taxonomy_segments_for_sort(card, "CARD", "Basketball")

    # BAR / ROUND with empty mint & non-empty subcat (lines 376, 381)
    bar = CollectionItem(workspace=ws, category="BAR", title="Generic")
    rnd = CollectionItem(workspace=ws, category="ROUND", title="Generic")
    assert taxonomy_segments_for_sort(rnd, "ROUND", "Sunshine Mint") == ("Rounds", "Sunshine Mint")
    with patch("apps.catalog.auto_sort._normalize_mint_or_pourer", return_value=""):
        assert taxonomy_segments_for_sort(bar, "BAR", "Uncategorized") == ("Bars & Ingots",)
        assert taxonomy_segments_for_sort(rnd, "ROUND", "Uncategorized") == ("Rounds",)

    # taxonomy_segments_from_candidate fallback when taxonomy_segments empty (line 408)
    with patch("apps.catalog.auto_sort.classify_item_deterministic") as mock_clf:
        mock_clf.return_value.taxonomy_segments = ()
        mock_clf.return_value.sort_category = "OTHER"
        mock_clf.return_value.sort_subcategory = "Uncategorized"
        assert taxonomy_segments_from_candidate({"title": "Token", "category": "OTHER"}) == ("Other",)

    # backfill_taxonomy_paths with --limit and --dry-run and skipped item (lines 29, 36-37, 39)
    CollectionItem.objects.create(workspace=ws, title="1921 Morgan Dollar", category="COIN")
    CollectionItem.objects.create(workspace=ws, title="Mystery", category="OTHER")
    out = io.StringIO()
    with patch(
        "apps.catalog.management.commands.backfill_taxonomy_paths.backfill_item_from_sort",
        side_effect=[None, type("A", (), {"path": "Coins/United States"})()],
    ):
        call_command("backfill_taxonomy_paths", "--limit=2", "--dry-run", stdout=out)
    assert "Coins/United States" in out.getvalue()


@pytest.mark.django_db
def test_accounts_models_and_totp_branches(user_a):
    user, ws, _ = user_a

    # WorkspaceInvitation save with pre-set token (line 190)
    inv = WorkspaceInvitation(workspace=ws, email="Inv@Example.com", invited_by=user, token="raw-tok-1")
    inv.save()
    assert inv.email == "inv@example.com"
    assert inv.token_hash

    # validate_ollama_url empty hostname & metadata host (lines 490, 502)
    with pytest.raises(ValueError, match="valid http"):
        validate_ollama_url("http://")
    with pytest.raises(ValueError, match="valid http"):
        validate_ollama_url("http://.")
    with pytest.raises(ValueError, match="metadata"):
        validate_ollama_url("http://metadata.google.internal")

    # validate_dedicated_subdomain taken & validate_dedicated_url blank (lines 729, 737)
    DedicatedServerInstance.objects.create(user=user, requested_subdomain="myvault")
    with pytest.raises(ValueError, match="already taken"):
        validate_dedicated_subdomain("myvault")
    assert validate_dedicated_url("   ") == ""

    # TOTP branches: non-multiple-of-8 padding, bad base32 exception, mismatch (lines 21, 40-41, 44)
    assert verify_totp_code("JBSWY3DPEB", "000000", now=0) is False
    assert verify_totp_code("!!!NOTBASE32!!!", "123456", now=0) is False


@pytest.mark.django_db
def test_valuation_services_and_tasks_branches(user_a, django_capture_on_commit_callbacks):
    _, ws, _ = user_a
    cache.clear()

    # refresh_spot_prices failure deletes cooldown & skips unknown metal (lines 91-93, 115)
    CollectionItem.objects.create(
        workspace=ws,
        category="COIN",
        title="Copper Coin",
        metal_type="COPPER",
        weight_value=Decimal("1.0"),
    )
    SpotPriceSnapshot.objects.create(metal_type="GOLD", price_usd_per_troy_oz=Decimal("2500.00"))
    with patch("apps.valuation.services.fetch_spot_prices_from_gold_api", side_effect=RuntimeError("down")):
        spots = refresh_spot_prices(ws)
        assert "GOLD" in spots

    # start_appraisal_job non-eager Transaction.on_commit + cap 429 (lines 1129, 1148-1151)
    item = CollectionItem.objects.create(workspace=ws, title="Test Coin", category="COIN")
    with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
        with patch("apps.valuation.tasks.appraise_item_task.delay") as mock_delay:
            with django_capture_on_commit_callbacks(execute=True):
                job = start_appraisal_job(item, ws, sync=False)
            assert job.status == AppraisalJob.Status.PENDING
            mock_delay.assert_called_once()

    with patch("apps.valuation.services._ACTIVE_APPRAISAL_CAP_PER_WORKSPACE", 1):
        item2 = CollectionItem.objects.create(workspace=ws, title="Blocked Coin", category="COIN")
        with pytest.raises(HttpError) as exc_info:
            start_appraisal_job(item2, ws, sync=False)
        assert exc_info.value.status_code == 429

    # Celery task lock contention & execution (valuation/tasks.py + catalog/tasks.py)
    cache.set("lock:valuation:refresh_spot_prices", True, 60)
    assert refresh_spot_prices_task() == {"skipped": "locked"}
    cache.delete("lock:valuation:refresh_spot_prices")

    with patch("apps.valuation.tasks._run_appraisal_job_thread") as mock_run:
        assert appraise_item_task(str(job.id)) == "done"
        mock_run.assert_called_once_with(str(job.id))
    cache.set(f"lock:valuation:appraisal:{job.id}", True, 60)
    assert appraise_item_task(str(job.id)) == "locked"
    cache.delete(f"lock:valuation:appraisal:{job.id}")

    AppraisalJob.objects.filter(id=job.id).update(updated_at=timezone.now() - timedelta(minutes=10))
    assert recover_orphaned_appraisal_jobs_task() >= 1

    cache.set("lock:valuation:deferred_ai", True, 60)
    assert process_deferred_ai_enrichment_task()["checked"] == 0
    cache.delete("lock:valuation:deferred_ai")

    cache.set("lock:valuation:reappraise_stale", True, 60)
    assert reappraise_stale_items_task()["checked"] == 0
    cache.delete("lock:valuation:reappraise_stale")

    # catalog.tasks.appraise_csv_batch_task (lines 60-75)
    assert appraise_csv_batch_task([str(item.id)], "00000000-0000-0000-0000-000000000000") == 0
    with patch("apps.valuation.services.start_appraisal_job", side_effect=[None, RuntimeError("err")]):
        assert appraise_csv_batch_task([str(item.id), "00000000-0000-0000-0000-000000000001"], str(ws.id)) == 1


@pytest.mark.django_db
def test_vision_cache_branches(user_a):
    _, ws, _ = user_a
    img1 = _jpeg((10, 20, 30))
    img2 = _jpeg((40, 50, 60))

    # Entry with 1 dhash (list) skipped when querying 2 images (line 109)
    # Entry with empty dhashes and legacy single dhash matched when querying 1 image (lines 121-125)
    from apps.vision.cache import compute_images_fingerprint

    sha1, dh1 = compute_images_fingerprint([(img1, "image/jpeg")])
    ImageIdentificationCache.objects.create(
        workspace=ws,
        sha256="a" * 64,
        dhash=dh1[0],
        dhashes=[],
        image_count=1,
        provider_used="gemini",
        parsed_candidate={"title": "Legacy Match", "category": "COIN"},
        expires_at=timezone.now() + timedelta(days=1),
    )
    assert lookup_image_cache(ws, [(img1, "image/jpeg"), (img2, "image/jpeg")]) is None
    hit = lookup_image_cache(ws, [(img1, "image/jpeg")])
    assert hit is not None and hit["parsed_candidate"]["title"] == "Legacy Match"

    ImageIdentificationCache.objects.create(
        workspace=ws,
        sha256="b" * 64,
        dhash=dh1[0],
        dhashes=dh1,
        image_count=2,
        provider_used="gemini",
        parsed_candidate={"title": "One Dhash", "category": "COIN"},
        expires_at=timezone.now() + timedelta(days=1),
    )
    assert lookup_image_cache(ws, [(img1, "image/jpeg"), (img2, "image/jpeg")]) is None

    # lookup_cert_cache DB exception branch (lines 198-199)
    with patch("apps.vision.models.CertLookupCache.objects.filter", side_effect=RuntimeError("db err")):
        assert lookup_cert_cache("PCGS", "12345678", workspace=ws) is None


@pytest.mark.django_db
def test_reference_sync_and_image_io_branches():
    from types import SimpleNamespace

    import httpx

    from apps.catalog import image_io
    from apps.catalog.reference_sync import _fetch_sync_json, run_weekly_static_sync

    # _fetch_sync_json: 429 retry then >10MB error
    r429 = SimpleNamespace(status_code=429, content=b"{}", raise_for_status=lambda: None, json=lambda: {})
    r_big = SimpleNamespace(
        status_code=200,
        content=b"x" * (10 * 1024 * 1024 + 1),
        raise_for_status=lambda: None,
        json=lambda: {},
    )
    mock_http = SimpleNamespace(get=lambda url, **kw: r429 if getattr(mock_http, "_n", 0) == 0 and not setattr(mock_http, "_n", 1) else r_big)
    with patch("time.sleep"):
        with pytest.raises(ValueError, match="10 MB"):
            _fetch_sync_json(mock_http, "https://example.com/a.json")

    # _fetch_sync_json: TransportError retries & raises
    def raise_transport(url, **kw):
        raise httpx.ConnectError("conn err")

    with patch("time.sleep"):
        with pytest.raises(httpx.ConnectError):
            _fetch_sync_json(SimpleNamespace(get=raise_transport), "https://example.com/b.json")

    # run_weekly_static_sync: cache.incr + cache error
    cache.set("ref:match:version", 2, timeout=None)
    res = run_weekly_static_sync(offline=True)
    assert res["status"] == "SUCCESS"
    with patch("django.core.cache.cache.add", side_effect=RuntimeError("redis down")):
        res2 = run_weekly_static_sync(offline=True)
        assert res2["status"] == "SUCCESS"

    # image_io branches
    class _BrokenOpts:
        def __setattr__(self, k, v):
            raise RuntimeError("ro")

    with patch("pillow_heif.options", _BrokenOpts()):
        image_io.configure_image_decoders()
    image_io._DECODERS_CONFIGURED = False
    with pytest.raises(ValueError, match="Empty"):
        image_io.safe_open_image(b"")

    pal = Image.new("P", (16, 16))
    clean_pal = image_io.strip_image_metadata(pal)
    assert clean_pal.mode == "P"

    small_png = io.BytesIO()
    Image.new("RGB", (10, 10)).save(small_png, format="PNG")
    with pytest.raises(ValueError, match="exceed 5px"):
        image_io.safe_open_image(small_png.getvalue(), max_edge=5)
    with patch.object(image_io, "MAX_IMAGE_PIXELS", 50):
        with pytest.raises(ValueError, match="pixel count"):
            image_io.safe_open_image(small_png.getvalue())
    from unittest.mock import MagicMock

    fake_img = MagicMock()
    fake_img.__enter__.return_value = SimpleNamespace(format="PNG", size=(0, 10))
    with patch("PIL.Image.open", return_value=fake_img):
        with pytest.raises(ValueError, match="Invalid image dimensions"):
            image_io.safe_open_image(small_png.getvalue())


@pytest.mark.django_db
def test_auth_billing_and_identify_merge_branches(api_client, user_a):
    from types import SimpleNamespace

    from apps.accounts import auth as auth_mod
    from apps.accounts.billing_api import _verify_apple_receipt, _verify_google_purchase
    from apps.vision.identify_merge import merge_identify_faces

    user, _, _ = user_a

    # auth.py branches
    assert auth_mod._is_trusted_proxy("not-an-ip") is False
    with override_settings(TRUSTED_PROXY_CIDRS=[]):
        req = SimpleNamespace(META={"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "bad-ip, 10.0.0.2"})
        # Not trusted -> returns REMOTE_ADDR
        assert auth_mod.get_client_ip(req) == "10.0.0.1"
    import ipaddress

    with override_settings(TRUSTED_PROXY_CIDRS=[ipaddress.ip_network("10.0.0.0/8")]):
        req2 = SimpleNamespace(META={"REMOTE_ADDR": "10.0.0.1", "HTTP_X_FORWARDED_FOR": "bad-ip, 10.0.0.2"})
        assert auth_mod.get_client_ip(req2) == "bad-ip"

    fake_redis_client = SimpleNamespace(eval=lambda *a: 1)
    fake_raw = SimpleNamespace(get_client=lambda write=True: fake_redis_client)
    with patch("apps.accounts.auth.cache", SimpleNamespace(_cache=fake_raw)):
        assert auth_mod._atomic_incr("rl:lua:1", 60) == 1
    bad_redis = SimpleNamespace(eval=lambda *a: (_ for _ in ()).throw(RuntimeError("lua err")))
    with patch("apps.accounts.auth.cache", SimpleNamespace(_cache=SimpleNamespace(get_client=lambda write=True: bad_redis), add=lambda *a, **kw: True)):
        assert auth_mod._atomic_incr("rl:lua:fallback", 60) >= 1

    with patch.object(auth_mod.cache, "add", return_value=False):
        with patch.object(auth_mod.cache, "incr", side_effect=ValueError("missing")):
            assert auth_mod._atomic_incr("rl:nonint", 60) == 1

    with override_settings(AUTH_RATE_LIMIT_MAX_ATTEMPTS=1):
        req3 = SimpleNamespace(META={"REMOTE_ADDR": "198.51.100.5"})
        auth_mod.enforce_rate_limit(req3, "test_acct_rl", identifier="u@example.com")
        req4 = SimpleNamespace(META={"REMOTE_ADDR": "198.51.100.6"})
        with pytest.raises(auth_mod.RateLimitExceeded):
            auth_mod.enforce_rate_limit(req4, "test_acct_rl", identifier="u@example.com")

    with override_settings(JWT_SIGNING_KEYS=None):
        assert auth_mod._get_jwt_signing_keys()[0][0] == "default"
    tok = auth_mod.issue_access_token(user)
    assert auth_mod.decode_access_token(tok, expected_typ="refresh") is None

    # billing_api.py branches
    with override_settings(APPLE_SHARED_SECRET="sec"):
        assert _verify_apple_receipt("", "tx1") is False
        r21007 = SimpleNamespace(status_code=200, json=lambda: {"status": 21007})
        r_ok = SimpleNamespace(status_code=200, json=lambda: {"status": 0})
        r_fail = SimpleNamespace(status_code=500, json=lambda: {})
        with patch("httpx.Client") as mc:
            mc.return_value.__enter__.return_value.post.side_effect = [r21007, r_ok]
            assert _verify_apple_receipt("rcpt", "tx1") is True
            mc.return_value.__enter__.return_value.post.side_effect = [r_fail]
            assert _verify_apple_receipt("rcpt", "tx1") is False
            mc.return_value.__enter__.return_value.post.side_effect = [r21007, r_fail]
            assert _verify_apple_receipt("rcpt", "tx1") is False

    with override_settings(GOOGLE_PLAY_SERVICE_ACCOUNT_JSON="{}"):
        assert _verify_google_purchase("com.stackerstash.plus.monthly", "tok123") is True

    assert api_client.post("/api/v1/billing/iap/apple-notifications", data=b"{bad", content_type="application/json").status_code == 400
    assert api_client.post("/api/v1/billing/iap/google-rtdn", data=b"{bad", content_type="application/json").status_code == 400

    # identify_merge.py branches
    assert merge_identify_faces(None, None).merged == {}
    assert merge_identify_faces(None, {"title": "BackOnly"}).merged["title"] == "BackOnly"
    res_m = merge_identify_faces(
        {
            "title": "Same",
            "cert_number": "123",
            "grading_service": "PCGS",
            "grade": "MS65",
            "serial_number": "SN1",
            "set_name": "Base",
            "country": "USA",
            "year": "1921",
            "ai_confidence": "bad",
            "field_confidences": {"year": "bad", "country": 0.95},
        },
        {
            "title": "Same",
            "grade": "MS64",
            "country": "Canada",
            "year": "1922",
            "ai_confidence": 0.05,
            "field_confidences": {"year": 0.06},
        },
    )
    assert res_m.merged["title"] == "Same"
    assert res_m.merged["grade"] == "MS65"
    assert res_m.merged["country"] == "USA"
    res_m2 = merge_identify_faces(
        {"grade": "MS64", "year": "1921", "ai_confidence": 0.68},
        {"cert_number": "999", "grade": "MS66", "year": "1922", "ai_confidence": 0.7},
    )
    assert res_m2.merged["grade"] == "MS66"
    assert res_m2.merged["year"] == "1922"


@pytest.mark.django_db
def test_settings_providers_and_taxonomy_branches(monkeypatch, user_a):
    import importlib
    import sys
    from types import SimpleNamespace

    import httpx

    import config.settings as settings_mod
    from apps.catalog import taxonomy as tax_mod
    from apps.valuation import providers as prov_mod

    _, ws, _ = user_a

    # 1. config/settings.py: REDIS_URL missing, RedisCache non-pytest branch, JWT_SIGNING_KEYS, MEDIA_STORAGE_BACKEND=s3
    from cryptography.fernet import Fernet

    long_secret = "p" * 60
    saved_pytest = sys.modules.get("pytest")
    try:
        monkeypatch.setenv("DJANGO_DEBUG", "false")
        monkeypatch.setenv("DJANGO_SECRET_KEY", long_secret)
        monkeypatch.setenv("DJANGO_ALLOWED_HOSTS", "stackerstash.com")
        monkeypatch.setenv("DATABASE_URL", "postgres://u:p@localhost:5432/db")
        monkeypatch.setenv("FIELD_ENCRYPTION_KEY", Fernet.generate_key().decode("ascii"))
        monkeypatch.setenv("REDIS_URL", "")
        with pytest.raises(RuntimeError, match="REDIS_URL"):
            importlib.reload(settings_mod)

        monkeypatch.setenv("REDIS_URL", "redis://localhost:6379/0")
        monkeypatch.setenv("JWT_SIGNING_KEYS", "k1:secret1,secret2")
        monkeypatch.setenv("MEDIA_STORAGE_BACKEND", "s3")
        monkeypatch.setenv("AWS_STORAGE_BUCKET_NAME", "test-bucket")
        sys.modules.pop("pytest", None)
        importlib.reload(settings_mod)
        assert settings_mod.CACHES["default"]["BACKEND"].endswith("RedisCache")
        assert ("k1", "secret1") in settings_mod.JWT_SIGNING_KEYS
        assert ("k2", "secret2") in settings_mod.JWT_SIGNING_KEYS
        assert settings_mod.STORAGES["default"]["BACKEND"].endswith("S3Storage")
    finally:
        if saved_pytest is not None:
            sys.modules["pytest"] = saved_pytest
        monkeypatch.setenv("DJANGO_DEBUG", "true")
        monkeypatch.setenv("MEDIA_STORAGE_BACKEND", "local")
        monkeypatch.delenv("JWT_SIGNING_KEYS", raising=False)
        monkeypatch.delenv("FIELD_ENCRYPTION_KEY", raising=False)
        monkeypatch.delenv("DATABASE_URL", raising=False)
        monkeypatch.delenv("DJANGO_ALLOWED_HOSTS", raising=False)
        importlib.reload(settings_mod)

    # 2. providers.py branches
    bad_cache = SimpleNamespace(
        get=lambda *a: (_ for _ in ()).throw(RuntimeError("r")),
        add=lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("a")),
        set=lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("s")),
        delete=lambda *a: (_ for _ in ()).throw(RuntimeError("d")),
        incr=lambda *a: (_ for _ in ()).throw(RuntimeError("i")),
    )
    r429 = SimpleNamespace(status_code=429)
    r200 = SimpleNamespace(status_code=200)
    with patch("django.core.cache.cache", bad_cache), patch("time.sleep"):
        mc = SimpleNamespace(get=lambda *a, **kw: r429 if getattr(mc, "_n", 0) == 0 and not setattr(mc, "_n", 1) else r200)
        assert prov_mod.resilient_get(mc, "https://example.com", provider_name="p1") is r200

        def boom(*a, **kw):
            raise httpx.ConnectError("net")

        with pytest.raises(httpx.ConnectError):
            prov_mod.resilient_get(SimpleNamespace(get=boom), "https://example.com", provider_name="p1", max_retries=1)
        assert prov_mod.resilient_get(SimpleNamespace(get=boom), "https://example.com", provider_name="p1", max_retries=-1) is None

        token_client = SimpleNamespace(post=lambda *a, **kw: SimpleNamespace(status_code=200, json=lambda: {"access_token": "tok"}))
        assert prov_mod._get_ebay_token(token_client, "id", "sec", "scope") == "tok"

    with patch("apps.valuation.providers.resilient_get", return_value=None):
        assert prov_mod.fetch_spot_prices_from_gold_api() == {}

    with patch("apps.valuation.providers._get_ebay_token", side_effect=RuntimeError("boom")):
        assert prov_mod._fetch_ebay_sold_raw(SimpleNamespace(), "q", "i", "s") is None
        assert prov_mod._fetch_ebay_active_raw(SimpleNamespace(), "q", "i", "s") is None

    req_obj = httpx.Request("GET", "https://www.pricecharting.com/api/product")
    resp_obj = httpx.Response(404, request=req_obj)
    with patch("httpx.Client") as mc_pc:
        mc_pc.return_value.__enter__.return_value.get.side_effect = httpx.HTTPStatusError("404", request=req_obj, response=resp_obj)
        assert prov_mod.lookup_pricecharting_card("Charizard_404_Cov", api_key="tok") is None

    # 3. taxonomy.py branches
    assert tax_mod._seed_branch(None, None, main=True) == 0
    assert tax_mod.ensure_path([]) is None
    assert tax_mod.ensure_path(["", "Coins"]) is not None
    root_node = tax_mod.TaxonomyNode.objects.get(path="Coins")
    assert tax_mod.assignment_from_node(root_node).sort_subcategory == ""

    for kwargs in [
        {"category": "PAPER", "title": "Silverback 1", "sort_category": ""},
        {"category": "PAPER", "title": "World Note", "sort_category": "", "sort_subcategory": "Canada"},
        {"category": "FLIPPER", "title": "2x2 Coin", "sort_category": ""},
        {"category": "COIN", "title": "Maple", "sort_category": "", "sort_subcategory": "Canada"},
        {"category": "CARD", "title": "Frack Pack", "sort_category": ""},
        {"category": "CARD", "title": "Charizard", "sort_category": "", "attributes": {"card_game": "Pokemon"}},
        {"category": "BAR", "title": "Valcambi Bar", "mint_or_refiner": "Valcambi", "sort_category": ""},
        {"category": "BAR", "title": "PAMP Bar", "mint_or_refiner": "PAMP", "sort_category": ""},
        {"category": "BAR", "title": "Sunshine Bar", "mint_or_refiner": "Sunshine", "sort_category": ""},
        {"category": "ROUND", "title": "Generic Round", "sort_category": "", "sort_subcategory": "Private"},
        {"category": "OTHER", "title": "Token", "sort_category": "", "sort_subcategory": "Medals"},
    ]:
        it = CollectionItem(workspace=ws, **kwargs)
        assert tax_mod.backfill_item_from_sort(it) is not None
    with patch("apps.catalog.taxonomy.ensure_path", return_value=None):
        assert tax_mod.backfill_item_from_sort(CollectionItem(workspace=ws, category="OTHER", title="X")) is None


@pytest.mark.django_db
def test_accounts_api_remaining_branches(api_client, user_a, django_capture_on_commit_callbacks):
    import json as _json
    import uuid
    from types import SimpleNamespace

    from django.contrib.auth import get_user_model

    from apps.accounts.api import _find_invitation, _issue_session_tokens, _schedule_media_cleanup
    from apps.accounts.auth import issue_access_token, issue_mfa_pending_token
    from apps.accounts.models import (
        PasswordResetToken,
        UserMFADevice,
        UserSession,
        WorkspaceInvitation,
        create_default_workspace_for_user,
    )
    from apps.accounts.totp import _totp_at, generate_totp_secret, hash_token

    User = get_user_model()
    user, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # _issue_session_tokens with explicit family_id (line 398)
    req = SimpleNamespace(headers={"User-Agent": "pytest"}, META={"REMOTE_ADDR": "127.0.0.1"})
    _, raw_ref = _issue_session_tokens(req, user, family_id=uuid.uuid4())
    assert raw_ref

    # /auth/refresh unknown + expired (lines 516, 525-527, 550)
    assert (
        api_client.post(
            "/api/v1/auth/refresh",
            data=_json.dumps({"refresh_token": "unknown-tok"}),
            content_type="application/json",
        ).status_code
        == 401
    )
    UserSession.objects.create(
        user=user,
        token_hash=hash_token("expired-ref-tok"),
        expires_at=timezone.now() - timedelta(minutes=1),
    )
    assert (
        api_client.post(
            "/api/v1/auth/refresh",
            data=_json.dumps({"refresh_token": "expired-ref-tok"}),
            content_type="application/json",
        ).status_code
        == 401
    )

    # /reset-password invalid + weak password (lines 648, 652-653)
    assert (
        api_client.post(
            "/api/v1/auth/reset-password",
            data=_json.dumps({"token": "bad", "new_password": "StrongPassword123!"}),
            content_type="application/json",
        ).status_code
        == 400
    )
    PasswordResetToken.objects.create(
        user=user,
        token_hash=hash_token("valid-reset-tok"),
        expires_at=timezone.now() + timedelta(minutes=10),
    )
    assert (
        api_client.post(
            "/api/v1/auth/reset-password",
            data=_json.dumps({"token": "valid-reset-tok", "new_password": "123"}),
            content_type="application/json",
        ).status_code
        == 400
    )

    # MFA error branches (lines 688, 712, 715, 718, 729, 747, 749)
    assert (
        api_client.post(
            "/api/v1/auth/mfa/enable",
            data=_json.dumps({"code": "000000"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/auth/mfa/disable",
            data=_json.dumps({"code": "000000"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/auth/mfa/verify",
            data=_json.dumps({"mfa_token": "bad", "code": "000000"}),
            content_type="application/json",
        ).status_code
        == 401
    )
    mfa_tok = issue_mfa_pending_token(user)
    assert (
        api_client.post(
            "/api/v1/auth/mfa/verify",
            data=_json.dumps({"mfa_token": mfa_tok, "code": "000000"}),
            content_type="application/json",
        ).status_code
        == 400
    )
    dev = UserMFADevice.objects.create(user=user, is_verified=True)
    dev.set_secret(generate_totp_secret())
    dev.save()
    assert (
        api_client.post(
            "/api/v1/auth/mfa/verify",
            data=_json.dumps({"mfa_token": mfa_tok, "code": "000000"}),
            content_type="application/json",
        ).status_code
        == 401
    )
    assert (
        api_client.post(
            "/api/v1/auth/mfa/disable",
            data=_json.dumps({"code": "000000"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    user.rotate_token_version()
    assert (
        api_client.post(
            "/api/v1/auth/mfa/verify",
            data=_json.dumps({"mfa_token": mfa_tok, "code": _totp_at(dev.get_secret(), 0)}),
            content_type="application/json",
        ).status_code
        == 401
    )

    # _schedule_media_cleanup exception (lines 763-764)
    bad_storage = SimpleNamespace(delete=lambda name: (_ for _ in ()).throw(RuntimeError("fs err")))
    with django_capture_on_commit_callbacks(execute=True):
        _schedule_media_cleanup([(bad_storage, "missing.jpg")])

    # _find_invitation blank & POST /invites/{preview,accept,decline} (lines 1186, 1314, 1320, 1325)
    assert _find_invitation("  ") is None
    invitee = User.objects.create_user(email="invitee_cov@example.com", password="pw", email_verified=True)
    create_default_workspace_for_user(invitee)
    inv_hdr = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(invitee)}"}
    inv1 = WorkspaceInvitation.objects.create(workspace=ws, email=invitee.email, invited_by=user)
    inv2 = WorkspaceInvitation.objects.create(workspace=ws, email=invitee.email, invited_by=user)
    assert (
        api_client.post(
            "/api/v1/auth/invites/preview",
            data=_json.dumps({"token": inv1.token}),
            content_type="application/json",
        ).status_code
        == 200
    )
    assert (
        api_client.post(
            "/api/v1/auth/invites/accept",
            data=_json.dumps({"token": inv1.token}),
            content_type="application/json",
            **inv_hdr,
        ).status_code
        == 200
    )
    assert (
        api_client.post(
            "/api/v1/auth/invites/decline",
            data=_json.dumps({"token": inv2.token}),
            content_type="application/json",
            **inv_hdr,
        ).status_code
        == 204
    )


@pytest.mark.django_db
def test_importer_remaining_branches(user_a, monkeypatch, django_capture_on_commit_callbacks):
    import socket

    from apps.catalog import importer as imp_mod

    _, ws, _ = user_a

    # _extract_mapped_row unknown target, _normalize_item_kwargs bad qty + millesimal purity, _is_public_ip, _validate_public_http_url creds
    assert imp_mod._extract_mapped_row({"Col": "val"}, {"Col": "unknown_target"}) == {}
    norm = imp_mod._normalize_item_kwargs({"title": "Silver Bar", "quantity": "bad", "purity": "999"})
    assert norm["quantity"] == 1
    assert norm["purity"] == Decimal("0.999000")
    assert imp_mod._is_public_ip("93.184.215.14") is True
    assert imp_mod._is_public_ip("127.0.0.1") is False
    with pytest.raises(ValueError, match="credentials"):
        imp_mod._validate_public_http_url("https://user:pass@example.com/a.jpg")

    monkeypatch.setattr(
        "config.safe_http.socket.getaddrinfo",
        lambda host, port, *a, **kw: [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.215.14", port or 443))],
    )

    # _download_and_validate_photo error branches (redirect missing location, too many redirects, bad ctype, oversized CL, oversized stream, empty, bad format)
    def make_stream_client(responses):
        idx = {"i": 0}

        class _StreamResp:
            def __init__(self, spec):
                self.is_redirect = spec.get("redirect", False)
                self.headers = spec.get("headers", {})
                self._chunks = spec.get("chunks", [b""])

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return None

            def raise_for_status(self):
                pass

            def iter_bytes(self):
                return iter(self._chunks)

        class _FakeClient:
            def __init__(self):
                from config.safe_http import PinnedSSRFSafeTransport

                self._transport = PinnedSSRFSafeTransport()

            def stream(self, method, url, **kw):
                spec = responses[min(idx["i"], len(responses) - 1)]
                idx["i"] += 1
                return _StreamResp(spec)

        return _FakeClient()

    assert "Location" in imp_mod._download_and_validate_photo(
        make_stream_client([{"redirect": True, "headers": {}}]), 1, "T", "https://cdn.example.com/1.jpg"
    )[1]
    assert "Too many redirects" in imp_mod._download_and_validate_photo(
        make_stream_client([{"redirect": True, "headers": {"location": "https://cdn.example.com/next.jpg"}}] * 5),
        1,
        "T",
        "https://cdn.example.com/1.jpg",
    )[1]
    assert "Content-Type" in imp_mod._download_and_validate_photo(
        make_stream_client([{"headers": {"content-type": "image/svg+xml"}}]),
        1,
        "T",
        "https://cdn.example.com/1.svg",
    )[1]
    assert "oversized" in imp_mod._download_and_validate_photo(
        make_stream_client([{"headers": {"content-type": "image/jpeg", "content-length": str(20 * 1024 * 1024)}}]),
        1,
        "T",
        "https://cdn.example.com/big.jpg",
    )[1]
    assert "oversized" in imp_mod._download_and_validate_photo(
        make_stream_client([{"headers": {"content-type": "image/jpeg", "content-length": "notint"}, "chunks": [b"x" * (imp_mod.MAX_PHOTO_BYTES + 1)]}]),
        1,
        "T",
        "https://cdn.example.com/big2.jpg",
    )[1]
    assert "Empty" in imp_mod._download_and_validate_photo(
        make_stream_client([{"headers": {"content-type": "image/jpeg"}, "chunks": [b""]}]),
        1,
        "T",
        "https://cdn.example.com/empty.jpg",
    )[1]
    gif_buf = io.BytesIO()
    Image.new("RGB", (10, 10)).save(gif_buf, format="GIF")
    assert "Unsupported image format" in imp_mod._download_and_validate_photo(
        make_stream_client([{"headers": {"content-type": "image/gif"}, "chunks": [gif_buf.getvalue()]}]),
        1,
        "T",
        "https://cdn.example.com/bad.gif",
    )[1]

    # _enqueue_csv_batch_appraisals empty & non-eager
    imp_mod._enqueue_csv_batch_appraisals([], ws.id)
    with override_settings(CELERY_TASK_ALWAYS_EAGER=False):
        with patch("apps.catalog.tasks.appraise_csv_batch_task.delay") as mock_delay:
            with django_capture_on_commit_callbacks(execute=True):
                imp_mod._enqueue_csv_batch_appraisals(["id1"], ws.id)
            mock_delay.assert_called_once()

    # import_mapped_csv: >100 columns, >5000 rows, blank mapped row, quota mid-batch, duplicate cert, slab_label_image_url, thumb error
    many_cols = ",".join(f"C{i}" for i in range(101)) + "\n" + ",".join("1" for _ in range(101)) + "\n"
    with pytest.raises(ValueError, match="100 columns"):
        imp_mod.import_mapped_csv(many_cols.encode(), ws)

    many_rows = "Title\n" + ("Coin\n" * 5001)
    with pytest.raises(ValueError, match="5000 rows"):
        imp_mod.import_mapped_csv(many_rows.encode(), ws)

    CollectionItem.objects.create(workspace=ws, title="Existing Cert", cert_number="DUP-999")
    csv_mixed = (
        b"Title,Cert Number,Slab Label Image\n"
        b",,\n"
        b"Dup Item,DUP-999,\n"
        b"First OK,OK-111,https://cdn.example.com/slab.jpg\n"
        b"Over Quota,OK-222,\n"
    )
    with (
        patch("apps.catalog.importer.get_remaining_active_item_slots", return_value=1),
        patch("apps.catalog.importer._download_and_validate_photo", return_value=((_jpeg(), 32, 32, "jpg"), None)),
        patch("apps.catalog.importer.generate_image_thumbnail", side_effect=RuntimeError("thumb err")),
    ):
        res_imp = imp_mod.import_mapped_csv(csv_mixed, ws, import_photos=True, auto_appraise=False)
    assert res_imp.created_count == 1
    assert any("no mapped values" in e["error"] for e in res_imp.errors)
    assert any("Duplicate cert_number" in e["error"] for e in res_imp.errors)
    assert any("quota reached" in e["error"] for e in res_imp.errors)


@pytest.mark.django_db
def test_catalog_api_remaining_branches(api_client, user_a):
    import json as _json

    from django.contrib.auth import get_user_model
    from django.core.files.uploadedfile import SimpleUploadedFile

    from apps.accounts.auth import issue_access_token
    from apps.catalog import api as cat_api
    from apps.catalog.models import ItemPhoto, TaxonomyNode

    user, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    # taxonomy/tree auto-seed when empty + staff taxonomy/seed (lines 748, 756-757)
    TaxonomyNode.objects.all().delete()
    assert api_client.get("/api/v1/catalog/taxonomy/tree", **headers).status_code == 200
    from apps.accounts.models import create_default_workspace_for_user

    staff = get_user_model().objects.create_user(email="staff_tax@example.com", password="pw", is_staff=True)
    create_default_workspace_for_user(staff)
    staff_hdr = {"HTTP_AUTHORIZATION": f"Bearer {issue_access_token(staff)}"}
    assert api_client.post("/api/v1/catalog/taxonomy/seed", **staff_hdr).status_code == 200

    # _validate_item_choices errors (lines 923, 929)
    assert (
        api_client.post(
            "/api/v1/catalog/items",
            data=_json.dumps({"title": "Bad", "category": "BADCAT"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/catalog/items",
            data=_json.dumps({"title": "Neg", "category": "COIN", "market_value_unit": "-1.00"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 400
    )

    # PATCH item taxonomy_path branches + non-editable field (lines 1225, 1236-1248)
    it = CollectionItem.objects.create(workspace=ws, title="Patch Coin", category="COIN")
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{it.id}",
            data=_json.dumps({"taxonomy_path": "Coins/United States"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 200
    )
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{it.id}",
            data=_json.dumps({"taxonomy_path": "Custom/Ungrounded"}),
            content_type="application/json",
            **headers,
        ).status_code
        == 200
    )
    assert (
        api_client.patch(
            f"/api/v1/catalog/items/{it.id}",
            data=_json.dumps({"taxonomy_path": ""}),
            content_type="application/json",
            **headers,
        ).status_code
        == 200
    )
    with patch.object(cat_api, "_EDITABLE_ITEM_FIELDS", cat_api._EDITABLE_ITEM_FIELDS - {"notes"}):
        assert (
            api_client.patch(
                f"/api/v1/catalog/items/{it.id}",
                data=_json.dumps({"notes": "ignored"}),
                content_type="application/json",
                **headers,
            ).status_code
            == 200
        )

    # _should_split_graded_slab_photos + _item_shape_hint + _upsert_item_photo (lines 1400, 1405, 1425-1437, 1494, 1500)
    with patch.object(CollectionItem, "is_card_item", False):
        assert cat_api._should_split_graded_slab_photos(CollectionItem(workspace=ws, category="SLAB", grading_service="PSA"), "OBVERSE", do_clean_cutout=True) is False
    assert cat_api._should_split_graded_slab_photos(CollectionItem(workspace=ws, category="SLAB", grading_service="PCGS", taxonomy_path="Cards/Frack"), "OBVERSE", do_clean_cutout=True) is False
    assert cat_api._item_shape_hint(CollectionItem(workspace=ws, category="OTHER", title="Utah Goldback"), "OBVERSE") == "note"

    it_sib = CollectionItem.objects.create(workspace=ws, title="Wide Coin", category="OTHER")
    ItemPhoto.objects.create(workspace=ws, item=it_sib, label="REVERSE", width=400, height=200)
    assert cat_api._item_shape_hint(it_sib, "OBVERSE") == "rect"

    with patch("apps.catalog.api.generate_image_thumbnail", side_effect=RuntimeError("thumb fail")):
        p1 = cat_api._upsert_item_photo(item=it, workspace=ws, label="OBVERSE", processed_bytes=_jpeg(), width=32, height=32, ext="jpg", is_primary=True)
        p2 = cat_api._upsert_item_photo(item=it, workspace=ws, label="OBVERSE", processed_bytes=_jpeg(), width=32, height=32, ext="jpg", is_primary=False)
        assert p2.is_primary is True and p1.id != p2.id

    # upload_item_photo slab split error/partial/empty & process_item_image error (lines 1563-1564, 1596, 1599, 1629-1630)
    slab_it = CollectionItem.objects.create(workspace=ws, title="Slab", category="SLAB", grading_service="PCGS")
    up = SimpleUploadedFile("s.jpg", _jpeg(), content_type="image/jpeg")
    with patch("apps.catalog.api.extract_coin_and_slab_images", side_effect=RuntimeError("bad img")):
        assert api_client.post(f"/api/v1/catalog/items/{slab_it.id}/photos", data={"file": up, "label": "OBVERSE", "clean_cutout": "true"}, **headers).status_code == 400
    up2 = SimpleUploadedFile("s2.jpg", _jpeg(), content_type="image/jpeg")
    with patch("apps.catalog.api.extract_coin_and_slab_images", return_value=(None, (_jpeg(), 32, 32, "jpg"))):
        assert api_client.post(f"/api/v1/catalog/items/{slab_it.id}/photos", data={"file": up2, "label": "OBVERSE", "clean_cutout": "true"}, **headers).status_code == 201
    up3 = SimpleUploadedFile("s3.jpg", _jpeg(), content_type="image/jpeg")
    with patch("apps.catalog.api.extract_coin_and_slab_images", return_value=(None, None)):
        assert api_client.post(f"/api/v1/catalog/items/{slab_it.id}/photos", data={"file": up3, "label": "OBVERSE", "clean_cutout": "true"}, **headers).status_code == 400
    up4 = SimpleUploadedFile("s4.jpg", _jpeg(), content_type="image/jpeg")
    with patch("apps.catalog.api.process_item_image", side_effect=RuntimeError("proc err")):
        assert api_client.post(f"/api/v1/catalog/items/{it.id}/photos", data={"file": up4, "label": "REVERSE"}, **headers).status_code == 400

    # /export/json streaming with 2+ items (lines 1830-1839)
    exp = api_client.get("/api/v1/catalog/items/export/json", **headers)
    assert exp.status_code == 200
    parsed = _json.loads(b"".join(exp.streaming_content).decode())
    assert len(parsed) >= 2

    # /import/csv >100 columns & >5000 rows (lines 1860, 1863)
    c101 = SimpleUploadedFile("c101.csv", (",".join(f"H{i}" for i in range(101)) + "\n").encode(), content_type="text/csv")
    assert api_client.post("/api/v1/catalog/items/import/csv", data={"file": c101}, **headers).status_code == 400
    r5001 = SimpleUploadedFile("r5001.csv", ("title\n" + ("Coin\n" * 5001)).encode(), content_type="text/csv")
    assert api_client.post("/api/v1/catalog/items/import/csv", data={"file": r5001}, **headers).status_code == 400


def test_ocr_remaining_branches():
    from apps.vision import ocr as ocr_mod

    # _get_ocr_engine double-checked lock (line 30)
    class _LockSetsEngine:
        def __enter__(self):
            ocr_mod._OCR_ENGINE = "sentinel"

        def __exit__(self, *a):
            return None

    orig_e, orig_l = ocr_mod._OCR_ENGINE, ocr_mod._OCR_LOCK
    try:
        ocr_mod._OCR_ENGINE = None
        ocr_mod._OCR_LOCK = _LockSetsEngine()
        assert ocr_mod._get_ocr_engine() == "sentinel"
    finally:
        ocr_mod._OCR_ENGINE, ocr_mod._OCR_LOCK = orig_e, orig_l

    img_bytes = _jpeg()
    # deadline expired & bad conf & max_lines truncation
    with patch("apps.vision.ocr._get_ocr_engine", return_value=lambda _b: ([([0], "L1", "bad_conf"), ([0], "L2", 0.9), ([0], "L3", 0.9)], None)):
        assert ocr_mod.extract_text_from_images([(img_bytes, "image/jpeg")], deadline=0.0) == ""
        assert ocr_mod.extract_text_from_images([(img_bytes, "image/jpeg")], max_lines=1) == "L2"

    # extract_barcode_hint safe_open_image error
    with patch("apps.vision.ocr.safe_open_image", side_effect=RuntimeError("corrupt")):
        assert ocr_mod.extract_barcode_hint([(img_bytes, "image/jpeg")]) == ""

    # parse_ocr_numismatic_hints all grading services, serials, metals, units, card games, rounds
    for snippet in [
        "PCGS BANKNOTE 64 EPQ 12345678",
        "PMG 66 EPQ A1234567B",
        "NGC 1234567-001",
        "CACG MS65",
        "ANACS AU58",
        "ICG PR69",
        "BGS 9.5",
        "CGC 9",
        "SGC 10",
        "TAG 10",
        "PLATINUM 1 KG",
        "PALLADIUM 1 OZ",
        "COPPER 1 OZ",
        "CANADA MAPLE LEAF",
        "1944 ONE CENT WHEAT",
        "1970 ONE CENT",
        "WIZARDS 1ST EDITION",
        "KONAMI 1ST EDITION",
        "ROOKIE CARD",
        "BANDAI 1ST EDITION",
        "1 OZ SILVER ROUND",
    ]:
        res = ocr_mod.parse_ocr_numismatic_hints(snippet)
        assert isinstance(res, dict) and res.get("title") is not None


@pytest.mark.django_db
def test_vision_services_remaining_branches(user_a):
    from apps.accounts.models import ProviderCredential
    from apps.vision import services as vis_svc

    _, ws, _ = user_a

    # _extract_json_block non-dict & _normalize_candidate bad field_confidence (lines 130, 194-195)
    with pytest.raises(ValueError, match="object"):
        vis_svc._extract_json_block("[1, 2]")
    cand = vis_svc._normalize_candidate({"title": "Eagle", "field_confidences": {"title": "bad"}, "ai_confidence": 0.8})
    assert cand["field_confidences"]["title"] == 0.8

    # _enrich_identify_taxonomy branches (lines 212-213, 216-218, 225-226)
    with patch("apps.catalog.taxonomy.seed_taxonomy", side_effect=RuntimeError("db")):
        with patch("apps.catalog.auto_sort.taxonomy_segments_from_candidate", return_value=()):
            out_empty = vis_svc._enrich_identify_taxonomy({"title": "X"}, grounded=False)
            assert out_empty["taxonomy_path"] == ""
        with patch("apps.catalog.taxonomy.ensure_path", return_value=None):
            out_ungr = vis_svc._enrich_identify_taxonomy({"title": "Eagle", "category": "COIN"}, grounded=False)
            assert out_ungr["taxonomy_path_grounded"] is False

    # _ocr_text_candidate_is_grounded & _cached_ocr_text_hit_is_safe (lines 696-777)
    assert vis_svc._ocr_text_candidate_is_grounded("CHARIZARD", {"card_game": "Pokemon"}, {"category": "CARD", "card_game": "Pokemon"}) is True
    assert vis_svc._ocr_text_candidate_is_grounded("1921 LIBERTY", {}, {"purity": "bad", "weight_value": "bad", "title": "1921", "metal_type": "NONE"}) is False
    assert vis_svc._ocr_text_candidate_is_grounded("1921 ONE DOLLAR", {}, {"title": "Silver", "metal_type": "SILVER", "denomination": "$1"}) is False
    assert vis_svc._ocr_text_candidate_is_grounded("100 DINAR", {}, {"title": "Coin", "denomination": "100 Dinar", "metal_type": "NONE"}) is True
    assert vis_svc._ocr_text_candidate_is_grounded("TWENTY PESO", {}, {"title": "Coin", "denomination": "$1 Peso", "metal_type": "NONE"}) is True
    assert vis_svc._ocr_text_candidate_is_grounded("RANDOM TEXT", {}, {"title": "Coin", "denomination": "500 Yen", "metal_type": "NONE"}) is False
    assert vis_svc._ocr_text_candidate_is_grounded("PLAIN", {}, {"title": "Mystery Coin", "metal_type": "NONE"}) is False
    assert vis_svc._ocr_text_candidate_is_grounded("PLAIN", {"series": "Morgan"}, {"title": "Morgan", "metal_type": "NONE"}) is True

    assert vis_svc._cached_ocr_text_hit_is_safe("OCR_TEXT", {"title": "SILVER ROUND", "metal_type": "NONE", "denomination": ""}) is False
    assert vis_svc._cached_ocr_text_hit_is_safe("OCR_TEXT", {"title": "LIBERTY", "metal_type": "GOLD", "denomination": ""}) is False
    assert vis_svc._cached_ocr_text_hit_is_safe("OCR_TEXT", {"title": "1921 COIN", "metal_type": "NONE", "denomination": ""}) is True

    # _build_vision_composite thumbnail clamp (line 984)
    big_buf = io.BytesIO()
    Image.new("RGB", (600, 600), color=(90, 90, 90)).save(big_buf, format="JPEG")
    comp = vis_svc._build_vision_composite([(big_buf.getvalue(), "image/jpeg"), (big_buf.getvalue(), "image/jpeg")], max_side=200)
    assert len(comp) == 1

    # _record_vision_success cache store error (lines 1021-1022)
    with patch("apps.vision.cache.store_image_cache", side_effect=RuntimeError("cache err")):
        vis_svc._record_vision_success(
            ws,
            "GEMINI",
            {"parsed": {"title": "Eagle", "ai_confidence": 0.9}},
            [(_jpeg(), "image/jpeg")],
            None,
            "camera",
        )

    # _normalize_ai_appraisal clamping (lines 1599, 1601)
    val_clamp, norm_clamp = vis_svc._normalize_ai_appraisal(
        {"low_usd": 200, "mid_usd": 100, "high_usd": 50},
        photo_inspected=True,
        is_raw_gradeable=False,
    )
    assert val_clamp == Decimal("100.00")
    assert norm_clamp["low_usd"] == "100.00" and norm_clamp["high_usd"] == "100.00"

    # identify_images: OCR_TEXT cache store error + ungrounded OCR fallback scrub (lines 1216-1217, 1384-1399)
    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=""),
        patch("apps.vision.services.extract_text_from_images", return_value="1921 UNITED STATES MORGAN DOLLAR"),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={"has_usable_hints": True, "title": "1921 Coin"}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._attempt_ocr_fallback", return_value={"provider_used": "OCR_TEXT", "candidate": {"title": "Silver Medal", "metal_type": "SILVER", "ai_confidence": 0.8}, "warning": ""}),
        patch("apps.vision.services._ocr_text_candidate_is_grounded", return_value=True),
        patch("apps.vision.cache.store_image_cache", side_effect=RuntimeError("err")),
    ):
        res_id = vis_svc.identify_images([(_jpeg(), "image/jpeg")], workspace=ws)
        assert res_id["provider_used"] == "OCR_TEXT"

    with (
        patch("apps.vision.cache.lookup_image_cache", return_value=None),
        patch("apps.vision.services.extract_barcode_hint", return_value=""),
        patch("apps.vision.services.extract_text_from_images", return_value="1921"),
        patch("apps.vision.services.parse_ocr_numismatic_hints", return_value={"has_usable_hints": True, "metal_type": "SILVER", "title": "Silver Medal"}),
        patch("apps.catalog.reference_catalog.match_static_reference", return_value=None),
        patch("apps.vision.services._ocr_text_candidate_is_grounded", return_value=False),
        patch("apps.vision.services._attempt_ocr_fallback", return_value={"provider_used": "OCR_TEXT", "candidate": {"title": "Silver Medal", "metal_type": "SILVER"}, "warning": ""}),
    ):
        res_scrub = vis_svc.identify_images([(_jpeg(), "image/jpeg")], workspace=ws)
        assert "Ungrounded text-only" in (res_scrub.get("warning") or "")

    # estimate_item_value_with_ai Groq & OpenRouter val is None break (lines 1824, 1852)
    c_groq = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.GROQ_API_KEY)
    c_groq.set_secret("g-key")
    c_groq.save()
    c_or = ProviderCredential(workspace=ws, provider=ProviderCredential.Provider.OPENROUTER_API_KEY)
    c_or.set_secret("o-key")
    c_or.save()
    item_ai = CollectionItem.objects.create(workspace=ws, title="AI Coin", category="COIN")
    with patch("apps.vision.services._call_openai_compat_chat", return_value={"parsed": {"mid_usd": 0}}):
        v_none, _ = vis_svc.estimate_item_value_with_ai(item_ai, ws)
        assert v_none is None







