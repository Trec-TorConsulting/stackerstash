"""Tests for kb-foundation-4-visual-reference-index."""

from __future__ import annotations

import json

import pytest
from django.core.management import call_command
from django.core.management.base import CommandError

from apps.vision.embeddings import get_category_thresholds
from apps.vision.models import VisualIndexRelease, VisualReferenceEmbedding
from apps.vision.visual_library import (
    activate_visual_release,
    build_visual_index_status,
    compute_manifest_sha256,
    evaluate_visual_coverage,
    validate_visual_manifest,
)


@pytest.mark.django_db
class TestVisualReferenceLibrary:
    def test_manifest_validation_enforces_license_category_and_types(self):
        entries = [
            "bad-item",
            {"reference_key": "us_morgan_dollar"},  # missing fields
            {
                "reference_key": "card_base1_4",
                "title": "Charizard",
                "category": "CARD",
                "side": "OBVERSE",
                "source": "x",
                "license": "CC0-1.0",
                "attribution": "a",
                "image_path": "p.jpg",
            },
            {
                "reference_key": "us_morgan_dollar",
                "title": "Morgan",
                "category": "COIN",
                "side": "OBVERSE",
                "source": "x",
                "license": "ALL_RIGHTS_RESERVED",
                "attribution": "a",
                "image_path": "p.jpg",
            },
            {
                "reference_key": "unknown_type",
                "title": "Unknown",
                "category": "COIN",
                "side": "OBVERSE",
                "source": "x",
                "license": "CC0-1.0",
                "attribution": "a",
                "image_path": "p.jpg",
            },
            {
                "reference_key": "us_morgan_dollar",
                "title": "Morgan Dollar",
                "category": "COIN",
                "side": "OBVERSE",
                "source": "Smithsonian Open Access",
                "license": "CC0-1.0",
                "attribution": "National Numismatic Collection",
                "image_path": "morgan_obv.jpg",
            },
        ]
        accepted, rejected = validate_visual_manifest(entries, known_types={"us_morgan_dollar"})
        assert len(accepted) == 1
        assert len(rejected) == 5
        assert {r["reason"] for r in rejected} >= {
            "not_an_object",
            "card_artwork_disallowed",
            "disallowed_license:ALL_RIGHTS_RESERVED",
            "unknown_type",
        }
        assert len(compute_manifest_sha256(accepted)) == 64

    def test_include_public_certs_is_disabled(self, tmp_path):
        manifest = tmp_path / "manifest.json"
        manifest.write_text("[]", encoding="utf-8")
        with pytest.raises(CommandError, match="disabled"):
            call_command("build_visual_reference_index", manifest=str(manifest), include_public_certs=True)

    def test_release_activation_model_mismatch_rollback_and_status_api(
        self, api_client, user_a, settings, tmp_path
    ):
        user, _, token = user_a
        settings.VISUAL_EMBEDDING_MODEL_VERSION = "siglip-v1"
        settings.VISUAL_CATEGORY_THRESHOLDS = {
            "PAPER": {"min_sim": 0.94, "min_margin": 0.08, "enabled": False}
        }
        assert get_category_thresholds("COIN")["min_sim"] == 0.90
        assert get_category_thresholds("PAPER")["enabled"] is False

        r1 = VisualIndexRelease.objects.create(
            version="2026.12.01", model_version="siglip-v1", item_count=2
        )
        r2 = VisualIndexRelease.objects.create(
            version="2026.12.02", model_version="siglip-v1", item_count=3
        )
        r_mismatch = VisualIndexRelease.objects.create(
            version="2026.12.bad", model_version="other-model", item_count=1
        )
        with pytest.raises(ValueError, match="Model mismatch"):
            activate_visual_release(str(r_mismatch.id))

        activate_visual_release(str(r1.id))
        r1.refresh_from_db()
        assert r1.status == VisualIndexRelease.Status.ACTIVE

        activate_visual_release(str(r2.id))
        r1.refresh_from_db()
        r2.refresh_from_db()
        assert r1.status == VisualIndexRelease.Status.RETIRED
        assert r2.status == VisualIndexRelease.Status.ACTIVE

        # Rollback
        activate_visual_release(str(r1.id))
        r1.refresh_from_db()
        assert r1.status == VisualIndexRelease.Status.ACTIVE

        VisualReferenceEmbedding.objects.create(
            reference_key="us_morgan_dollar",
            category="COIN",
            title="Morgan Dollar",
            model_version="siglip-v1",
            embedding_dim=4,
            embedding_blob=b"\x00" * 16,
        )
        cl = tmp_path / "checklist.json"
        cl.write_text(
            json.dumps(
                [
                    {"reference_key": "us_morgan_dollar", "title": "Morgan"},
                    {"reference_key": ""},
                    {"reference_key": "us_peace_dollar", "title": "Peace"},
                ]
            ),
            encoding="utf-8",
        )
        cov = evaluate_visual_coverage(json.loads(cl.read_text()), {"us_morgan_dollar"})
        assert cov["covered_count"] == 1
        assert cov["missing_count"] == 1

        status = build_visual_index_status(checklist_path=cl)
        assert status["active_release"]["version"] == "2026.12.01"
        assert status["counts_by_category"]["COIN"] == 1
        assert status["coverage"]["covered_count"] == 1

        headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
        assert api_client.get("/api/v1/vision/visual-index/status", **headers).status_code == 403
        user.is_staff = True
        user.save(update_fields=["is_staff"])
        resp = api_client.get("/api/v1/vision/visual-index/status", **headers)
        assert resp.status_code == 200
        assert resp.json()["active_release"]["version"] == "2026.12.01"
