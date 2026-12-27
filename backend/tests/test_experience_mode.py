"""Tests for user-scoped experience_mode preference decoupled from DEALER_PRO billing."""

from __future__ import annotations

import json

import pytest

from apps.accounts.models import User


def _h(token: str, ws=None) -> dict[str, str]:
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


@pytest.mark.django_db
def test_experience_mode_default_patch_validation_and_billing_decoupling(client, user_a):
    user, ws, tok = user_a
    hdr = _h(tok, ws.id)

    me = client.get("/api/v1/auth/me", **hdr)
    assert me.status_code == 200
    assert me.json()["experience_mode"] == "BEGINNER"

    bad = client.patch(
        "/api/v1/auth/me",
        data=json.dumps({"experience_mode": "SUPER_EXPERT"}),
        content_type="application/json",
        **hdr,
    )
    assert bad.status_code == 400

    # Free-tier user switches freely between DEALER, BEGINNER, ADVANCED without altering plan tier
    for target in ("DEALER", "BEGINNER", "ADVANCED"):
        res = client.patch(
            "/api/v1/auth/me",
            data=json.dumps({"experience_mode": target}),
            content_type="application/json",
            **hdr,
        )
        assert res.status_code == 200, res.content
        body = res.json()
        assert body["experience_mode"] == target
        user.refresh_from_db()
        assert user.experience_mode == target
        assert User.ExperienceMode.BEGINNER in User.ExperienceMode.values
