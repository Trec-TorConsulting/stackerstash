from __future__ import annotations

import json
from unittest.mock import patch

import pytest

from apps.accounts.models import ProductFeedback, User
from apps.catalog.models import CollectionItem


@pytest.mark.django_db
def test_onboarding_samples_feedback_and_presets(api_client, user_a, settings):
    alice, alice_ws, alice_token = user_a
    hdr = {"HTTP_AUTHORIZATION": f"Bearer {alice_token}"}

    # 1. Presets include all new stacker keys and exact Goldback / 90% constitutional weights
    presets_resp = api_client.get("/api/v1/catalog/items/presets", **hdr)
    assert presets_resp.status_code == 200
    presets = {p["key"]: p for p in presets_resp.json()}
    for key in ("ase-1oz", "maple-1oz", "silver-bar-10oz", "junk-90-10face", "age-1-10oz", "goldback-1"):
        assert key in presets
    assert presets["junk-90-10face"]["weight_value"] == "7.1500"
    assert presets["junk-90-10face"]["constitutional_series"] == "US_90_CIRC"
    assert presets["goldback-1"]["weight_value"] == "0.0010"
    assert presets["goldback-1"]["purity"] == "0.999900"

    # 2. Onboarding dismiss persists on user
    me_before = api_client.get("/api/v1/auth/me", **hdr).json()
    assert me_before["onboarding_dismissed_at"] is None
    assert me_before["onboarding_steps"]["has_items"] is False

    dis = api_client.post("/api/v1/auth/onboarding/dismiss", **hdr)
    assert dis.status_code == 200
    assert dis.json()["onboarding_dismissed_at"] is not None
    # Idempotent second call
    assert api_client.post("/api/v1/auth/onboarding/dismiss", **hdr).status_code == 200
    alice.refresh_from_db()
    assert alice.onboarding_dismissed_at is not None

    # 3. Sample insert succeeds on empty vault, 409 on non-empty vault, delete leaves real items
    ins = api_client.post("/api/v1/catalog/items/samples", **hdr)
    assert ins.status_code == 201
    assert ins.json()["created_count"] == 5
    sample_rows = list(CollectionItem.objects.filter(workspace=alice_ws))
    assert len(sample_rows) == 5
    assert all(r.is_sample and r.title.startswith("Sample —") for r in sample_rows)

    conflict = api_client.post("/api/v1/catalog/items/samples", **hdr)
    assert conflict.status_code == 409

    # Add a real item alongside samples, then delete samples -> real item remains
    real_item = CollectionItem.objects.create(
        workspace=alice_ws,
        category=CollectionItem.Category.COIN,
        title="My Real Morgan Dollar",
        is_sample=False,
    )
    rem = api_client.delete("/api/v1/catalog/items/samples", **hdr)
    assert rem.status_code == 200
    assert rem.json()["deleted_count"] == 5
    assert CollectionItem.objects.filter(workspace=alice_ws, is_sample=True).count() == 0
    assert CollectionItem.objects.filter(id=real_item.id).exists()

    # 4. Registration with ?plan=plus stores pending_checkout_tier and clear endpoint clears it
    reg = api_client.post(
        "/api/v1/auth/register",
        data=json.dumps({
            "email": "planbuyer@example.com",
            "password": "StrongPassword123!",
            "terms_accepted": True,
            "privacy_accepted": True,
            "plan": "plus",
        }),
        content_type="application/json",
    )
    assert reg.status_code == 201
    buyer_tok = reg.json()["access_token"]
    buyer_hdr = {"HTTP_AUTHORIZATION": f"Bearer {buyer_tok}"}
    assert reg.json()["user"]["pending_checkout_tier"] == "PLUS"
    clr = api_client.post("/api/v1/auth/pending-checkout/clear", **buyer_hdr)
    assert clr.status_code == 200
    assert clr.json()["pending_checkout_tier"] == ""
    assert api_client.post("/api/v1/auth/pending-checkout/clear", **buyer_hdr).status_code == 200
    assert User.objects.get(email="planbuyer@example.com").pending_checkout_tier == ""

    # 5. Feedback endpoint stores note, validates inputs, sends best-effort email, never echoes secrets
    assert (
        api_client.post(
            "/api/v1/feedback",
            data=json.dumps({"message": "   "}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/feedback",
            data=json.dumps({"message": "x" * 4001}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 400
    )
    assert (
        api_client.post(
            "/api/v1/feedback",
            data=json.dumps({"message": "Hello", "reply_email": "not-an-email"}),
            content_type="application/json",
            **hdr,
        ).status_code
        == 400
    )

    settings.RESEND_API_KEY = "re_test_key"
    with patch("apps.accounts.email.send_email", side_effect=RuntimeError("resend down")):
        fb_resp = api_client.post(
            "/api/v1/feedback",
            data=json.dumps({
                "message": "Love the melt calculator!",
                "route": "/collection",
                "reply_email": "reply@example.com",
            }),
            content_type="application/json",
            **hdr,
        )
    assert fb_resp.status_code == 201
    fb_body = fb_resp.json()
    assert alice_token not in json.dumps(fb_body)
    fb_row = ProductFeedback.objects.get(id=fb_body["id"])
    assert fb_row.user_id == alice.id
    assert fb_row.route == "/collection"
    assert fb_row.reply_email == "reply@example.com"
    assert "Love the melt calculator!" in fb_row.message
    assert str(fb_row)
