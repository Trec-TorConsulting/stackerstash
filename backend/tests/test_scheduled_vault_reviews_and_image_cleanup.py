"""Tests for scheduled-vault-reviews-and-image-cleanup (Tasks 1-5)."""

from __future__ import annotations

import io
import json
from datetime import timedelta
from decimal import Decimal
from unittest.mock import patch

import pytest
from django.core.cache import cache
from django.core.files.base import ContentFile
from django.core.management import call_command
from django.utils import timezone
from PIL import Image, ImageDraw

from apps.accounts.models import WorkspaceMembership
from apps.catalog.canonical_identity import canonicalize_collection_item
from apps.catalog.collection_learning import write_set_learning
from apps.catalog.fractional_metal import apply_fractional_specs_to_item
from apps.catalog.image_cleanup import (
    IMAGE_CLEANUP_PIPELINE_VERSION,
    evaluate_and_clean_photo,
    prune_expired_photo_backups,
)
from apps.catalog.locks import is_field_locked, is_item_locked, is_photo_locked
from apps.catalog.models import CollectionItem, ItemPhoto, VaultReviewRun
from apps.catalog.reference_models import ReferenceSyncLog
from apps.catalog.tasks import (
    check_kb_updates_and_propagate_task,
    daily_vault_review_and_cleanup_task,
)
from apps.catalog.vault_uplift import (
    bump_kb_revision,
    compute_kb_revision,
    run_daily_vault_review_and_cleanup,
    run_hourly_kb_delta_check,
)
from apps.catalog.weight_and_metal import apply_stamped_weight_and_metal_to_item
from apps.valuation.models import SpotPriceSnapshot
from apps.valuation.services import appraise_item
from apps.valuation.tasks import reappraise_stale_items
from config import settings as app_settings


def _jpeg(w: int = 200, h: int = 200, color=(40, 40, 40)) -> bytes:
    img = Image.new("RGB", (w, h), color)
    draw = ImageDraw.Draw(img)
    draw.ellipse((40, 40, w - 40, h - 40), fill=(210, 190, 130))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=92)
    return buf.getvalue()


@pytest.mark.django_db
def test_post_delete_signal_cleans_original_image(user_a, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="Test Coin", category="COIN")
    photo = ItemPhoto.objects.create(
        workspace=ws,
        item=item,
        image=ContentFile(_jpeg(), name="front.jpg"),
        thumbnail=ContentFile(_jpeg(80, 80), name="thumb.jpg"),
        original_image=ContentFile(_jpeg(), name="orig.jpg"),
        original_expires_at=timezone.now() + timedelta(days=30),
        is_primary=True,
    )
    orig_path = photo.original_image.path
    img_path = photo.image.path
    thumb_path = photo.thumbnail.path
    assert (tmp_path / orig_path.split(str(tmp_path) + "/")[-1]).exists()
    with patch("django.db.transaction.on_commit", side_effect=lambda fn: fn()):
        photo.delete()
    import os

    assert not os.path.exists(orig_path)
    assert not os.path.exists(img_path)
    assert not os.path.exists(thumb_path)


@pytest.mark.django_db
def test_centralized_lock_hierarchy_and_live_melt_exception(user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.00"))
    locked_item = CollectionItem.objects.create(
        workspace=ws,
        title="Custom Silver Round",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("1.0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        fine_troy_oz=Decimal("0.999"),
        market_value_unit=Decimal("99.00"),
        is_locked=True,
    )
    assert is_item_locked(locked_item) is True
    assert is_field_locked(locked_item, "title") is True
    assert is_field_locked(locked_item, "market_value_unit") is True
    assert is_field_locked(locked_item, "melt_value_unit") is False

    assert canonicalize_collection_item(locked_item) is False
    assert apply_stamped_weight_and_metal_to_item(locked_item) is False
    assert apply_fractional_specs_to_item(locked_item) is False

    # Appraisal refreshes live spot melt without overwriting locked title/market_value
    appraise_item(locked_item, ws)
    locked_item.refresh_from_db()
    assert locked_item.title == "Custom Silver Round"
    assert locked_item.market_value_unit == Decimal("99.00")
    assert locked_item.melt_value_unit == Decimal("29.97")

    # Field-level USER & sort_override locks on unlocked item
    unlocked = CollectionItem.objects.create(
        workspace=ws,
        title="1921 Morgan Dollar",
        category="COIN",
        specs_provenance={"title": "USER", "market_value_unit": "USER"},
        sort_override=True,
    )
    assert is_field_locked(unlocked, "title") is True
    assert is_field_locked(unlocked, "taxonomy_path") is True
    assert is_field_locked(unlocked, "mintage") is False

    # Stale reappraisal skips locked items while refreshing melt
    stale = reappraise_stale_items(stale_days=0, batch_size=10)
    assert stale["skipped_locked"] >= 1


@pytest.mark.django_db
def test_kb_revision_delta_detection_and_celery_schedule(user_a, monkeypatch):
    cache.clear()
    _, ws, _ = user_a
    CollectionItem.objects.create(workspace=ws, title="1921 Morgan", category="COIN")

    rev1 = compute_kb_revision(use_cache=False)
    ReferenceSyncLog.objects.create(
        sync_tier=ReferenceSyncLog.SyncTier.DAILY,
        status=ReferenceSyncLog.Status.SUCCESS,
        records_upserted=5,
        completed_at=timezone.now(),
    )
    rev2 = bump_kb_revision()
    assert rev2 != rev1

    write_set_learning(
        "morgan_dollar",
        [{"slot_key": "1921-p", "title": "1921 Morgan Dollar"}],
        confidence=0.95,
        category="COIN",
    )
    rev3 = compute_kb_revision(use_cache=False)
    assert rev3 != rev2

    # Hourly delta updates outdated workspace once, then skips when synced
    delta1 = run_hourly_kb_delta_check()
    assert delta1["workspaces_updated"] == 1
    ws.refresh_from_db()
    assert ws.last_kb_synced_version == rev3
    assert ws.last_kb_synced_at is not None

    delta2 = run_hourly_kb_delta_check()
    assert delta2["workspaces_updated"] == 0

    # Schedule assertions (post-04:15 UTC)
    sched = app_settings.CELERY_BEAT_SCHEDULE
    assert "daily-vault-review-and-cleanup" in sched
    assert "check-kb-updates-hourly" in sched
    assert sched["daily-vault-review-and-cleanup"]["schedule"].hour == {4}
    assert sched["daily-vault-review-and-cleanup"]["schedule"].minute == {45}

    # Tasks respect locks and execute cleanly
    assert check_kb_updates_and_propagate_task()["workspaces_updated"] == 0
    assert daily_vault_review_and_cleanup_task()["kb_version"] == rev3
    assert VaultReviewRun.objects.filter(workspace=ws).exists()

    # Management command dry-run
    call_command("review_vaults", workspace_id=str(ws.id), dry_run=True)


@pytest.mark.django_db
def test_cv_image_cleanup_gate_backup_prune_and_locking(user_a, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    _, ws, _ = user_a
    item = CollectionItem.objects.create(workspace=ws, title="1921 Morgan Dollar", category="COIN")
    photo = ItemPhoto.objects.create(
        workspace=ws,
        item=item,
        image=ContentFile(_jpeg(400, 400), name="coin.jpg"),
        label="OBVERSE",
        is_primary=True,
    )

    # 1. No improvement -> SKIPPED_ALREADY_CLEAN, stamps version without creating backup
    with (
        patch("apps.catalog.image_cleanup.deskew_tilted_rectangle", side_effect=lambda im, **kw: (im, 0.0)),
        patch("apps.catalog.image_cleanup.detect_subject_crop_box", return_value=(0, 0, 400, 400)),
        patch("apps.catalog.image_cleanup.ensure_content_upright", side_effect=lambda im, **kw: im),
        patch("apps.catalog.image_cleanup.analyze_image_quality_and_forensics", return_value={"status": "VERIFIED", "warnings": []}),
    ):
        res_skip = evaluate_and_clean_photo(photo)
    assert res_skip["status"] == ItemPhoto.CleanupStatus.SKIPPED_ALREADY_CLEAN
    assert res_skip["cleaned"] is False
    photo.refresh_from_db()
    assert photo.cleanup_pipeline_version == IMAGE_CLEANUP_PIPELINE_VERSION
    assert not photo.original_image

    # 2. Crop improvement >= 8% + glare warning -> CLEANED/FLAGGED + 30-day backup
    photo.cleanup_pipeline_version = 0
    photo.save(update_fields=["cleanup_pipeline_version"])
    with (
        patch("apps.catalog.image_cleanup.deskew_tilted_rectangle", side_effect=lambda im, **kw: (im, 2.5)),
        patch("apps.catalog.image_cleanup.detect_subject_crop_box", return_value=(40, 40, 320, 320)),
        patch("apps.catalog.image_cleanup.ensure_content_upright", side_effect=lambda im, **kw: im),
        patch("apps.catalog.image_cleanup.analyze_image_quality_and_forensics", return_value={"status": "FLAGGED", "warnings": ["Severe glare detected"]}),
        patch("apps.catalog.image_cleanup.process_item_image", return_value=(_jpeg(280, 280), 280, 280, "jpg")),
        patch("apps.catalog.image_cleanup.generate_image_thumbnail", return_value=(_jpeg(120, 120), 120, 120, "webp")),
    ):
        res_clean = evaluate_and_clean_photo(photo)
    assert res_clean["cleaned"] is True
    assert res_clean["status"] == ItemPhoto.CleanupStatus.FLAGGED
    photo.refresh_from_db()
    assert bool(photo.original_image)
    assert photo.original_expires_at is not None

    # 3. Expired backup pruning leaves active image intact
    photo.original_expires_at = timezone.now() - timedelta(days=1)
    photo.save(update_fields=["original_expires_at"])
    active_name = photo.image.name
    assert prune_expired_photo_backups() == 1
    photo.refresh_from_db()
    assert not photo.original_image
    assert photo.image.name == active_name

    # 4. Locked photo is skipped
    photo.is_locked = True
    photo.save(update_fields=["is_locked"])
    assert is_photo_locked(photo) is True
    assert evaluate_and_clean_photo(photo)["status"] == ItemPhoto.CleanupStatus.SKIPPED_LOCKED


@pytest.mark.django_db
def test_catalog_lock_revert_and_reports_api(api_client, user_a, user_b, tmp_path, settings):
    settings.MEDIA_ROOT = tmp_path
    _, ws, token_a = user_a
    user_b_obj, _, token_b = user_b
    WorkspaceMembership.objects.create(workspace=ws, user=user_b_obj, role=WorkspaceMembership.Role.VIEWER)

    hdr_a = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}
    hdr_b = {"HTTP_AUTHORIZATION": f"Bearer {token_b}", "HTTP_X_WORKSPACE_ID": str(ws.id)}

    item = CollectionItem.objects.create(workspace=ws, title="1921 Morgan Dollar", category="COIN")
    photo = ItemPhoto.objects.create(
        workspace=ws,
        item=item,
        image=ContentFile(_jpeg(250, 250), name="cleaned.jpg"),
        original_image=ContentFile(_jpeg(400, 400), name="orig.jpg"),
        original_expires_at=timezone.now() + timedelta(days=20),
        cleanup_status=ItemPhoto.CleanupStatus.CLEANED,
        width=250,
        height=250,
        is_primary=True,
    )

    # VIEWER blocked on item lock, photo lock, and revert
    assert api_client.patch(f"/api/v1/catalog/items/{item.id}", data=json.dumps({"is_locked": True}), content_type="application/json", **hdr_b).status_code == 403
    assert api_client.patch(f"/api/v1/catalog/items/{item.id}/photos/{photo.id}", data=json.dumps({"is_locked": True}), content_type="application/json", **hdr_b).status_code == 403
    assert api_client.post(f"/api/v1/catalog/items/{item.id}/photos/{photo.id}/revert", **hdr_b).status_code == 403

    # EDITOR locks item, rotates photo (auto-locks), then reverts to original
    res_item = api_client.patch(
        f"/api/v1/catalog/items/{item.id}",
        data=json.dumps({"is_locked": True}),
        content_type="application/json",
        **hdr_a,
    )
    assert res_item.status_code == 200
    assert res_item.json()["is_locked"] is True

    res_lock = api_client.patch(
        f"/api/v1/catalog/items/{item.id}/photos/{photo.id}",
        data=json.dumps({"is_locked": False}),
        content_type="application/json",
        **hdr_a,
    )
    assert res_lock.status_code == 200
    assert res_lock.json()["is_locked"] is False
    assert res_lock.json()["has_reversible_original"] is True

    res_rev = api_client.post(f"/api/v1/catalog/items/{item.id}/photos/{photo.id}/revert", **hdr_a)
    assert res_rev.status_code == 200
    rbody = res_rev.json()
    assert rbody["is_locked"] is True
    assert rbody["has_reversible_original"] is False
    assert rbody["cleanup_status"] == "REVERTED"
    assert rbody["width"] == 400

    # Daily review creates run, and VIEWER + EDITOR can read vault_review in reports
    run_daily_vault_review_and_cleanup(max_photos_per_run=5)
    rep = api_client.get("/api/v1/valuation/reports", **hdr_b)
    assert rep.status_code == 200
    vr = rep.json()["vault_review"]
    assert vr["last_reviewed_at"] is not None
    assert vr["latest_run"] is not None
    assert any(f["flag_type"] == "missing_reverse_photo" for f in vr["actionable_flags"])
