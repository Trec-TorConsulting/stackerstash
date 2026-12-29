from __future__ import annotations

import uuid

from django.db import models

from apps.accounts.models import Workspace


class IdentificationJob(models.Model):
    """Audit log of Vision AI identification attempts per workspace."""

    class Status(models.TextChoices):
        SUCCEEDED = "SUCCEEDED", "Succeeded"
        MANUAL_FALLBACK = "MANUAL_FALLBACK", "Manual Fallback"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="identification_jobs"
    )
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.SUCCEEDED)
    provider_used = models.CharField(max_length=32, default="MANUAL")
    parsed_candidate = models.JSONField(default=dict, blank=True)
    raw_response = models.JSONField(default=dict, blank=True)
    error_message = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class ImageIdentificationCache(models.Model):
    """Cached item identification results keyed by SHA-256 and perceptual dHash."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="image_id_caches"
    )
    sha256 = models.CharField(max_length=64, db_index=True)
    dhash = models.CharField(max_length=32, db_index=True, blank=True, default="")
    dhashes = models.JSONField(default=list, blank=True)
    image_count = models.PositiveSmallIntegerField(default=1)
    provider_used = models.CharField(max_length=32, default="CACHE")
    parsed_candidate = models.JSONField(default=dict, blank=True)
    hit_count = models.PositiveIntegerField(default=0)
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        unique_together = [("workspace", "sha256")]
        indexes = [
            models.Index(fields=["workspace", "-updated_at"], name="vis_imgcache_ws_upd_idx"),
            models.Index(fields=["expires_at"], name="vis_imgcache_exp_idx"),
        ]
        ordering = ["-updated_at"]


class CertLookupCache(models.Model):
    """Server-side cache for verified grading slab cert & numismatic lookups."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace,
        on_delete=models.CASCADE,
        related_name="cert_lookup_caches",
    )
    grading_service = models.CharField(max_length=24, db_index=True)
    cert_number = models.CharField(max_length=64, db_index=True)
    payload = models.JSONField(default=dict, blank=True)
    source = models.CharField(max_length=32, default="CERT_LOOKUP")
    expires_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["workspace", "grading_service", "cert_number"],
                name="uniq_cert_lookup_ws_svc_cert",
            )
        ]
        indexes = [
            models.Index(fields=["workspace", "-updated_at"], name="vis_certcache_ws_upd_idx"),
            models.Index(fields=["expires_at"], name="vis_certcache_exp_idx"),
        ]
        ordering = ["-updated_at"]


class PublicCertIdentity(models.Model):
    """Deployment-wide cert identity. No prices, raw provider bodies, or vault ids."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    grading_service = models.CharField(max_length=24)
    cert_number = models.CharField(max_length=64)
    grade = models.CharField(max_length=32, blank=True, default="")
    designation = models.CharField(max_length=64, blank=True, default="")
    year = models.CharField(max_length=16, blank=True, default="")
    denomination = models.CharField(max_length=64, blank=True, default="")
    title = models.CharField(max_length=200, blank=True, default="")
    mint_mark = models.CharField(max_length=16, blank=True, default="")
    series = models.CharField(max_length=120, blank=True, default="")
    variety = models.CharField(max_length=120, blank=True, default="")
    country = models.CharField(max_length=100, blank=True, default="")
    composition = models.CharField(max_length=120, blank=True, default="")
    metal_type = models.CharField(max_length=16, blank=True, default="")
    weight = models.CharField(max_length=64, blank=True, default="")
    population = models.PositiveIntegerField(null=True, blank=True)
    population_higher = models.PositiveIntegerField(null=True, blank=True)
    official_images = models.JSONField(default=list, blank=True)
    verification_status = models.CharField(max_length=16, blank=True, default="VERIFIED")
    verification_source = models.CharField(max_length=64, blank=True, default="")
    verification_url = models.CharField(max_length=512, blank=True, default="")
    catalog_numbers = models.JSONField(default=dict, blank=True)
    expires_at = models.DateTimeField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["grading_service", "cert_number"],
                name="uniq_public_cert_identity_svc_cert",
            )
        ]


class VisualReferenceEmbedding(models.Model):
    """Deployment-wide visual reference embeddings (tenant-safe: no vault/user/photo/serial data)."""

    class Side(models.TextChoices):
        OBVERSE = "OBVERSE", "Obverse"
        REVERSE = "REVERSE", "Reverse"
        COMPOSITE = "COMPOSITE", "Composite"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reference_key = models.CharField(max_length=128, db_index=True)
    category = models.CharField(max_length=24, default="COIN")
    series = models.CharField(max_length=120, blank=True, default="")
    title = models.CharField(max_length=200)
    side = models.CharField(max_length=16, choices=Side.choices, default=Side.OBVERSE)
    model_version = models.CharField(max_length=64, db_index=True, default="siglip-base-v1")
    embedding_dim = models.PositiveSmallIntegerField()
    embedding_blob = models.BinaryField()
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["reference_key", "side", "model_version"],
                name="uniq_visual_ref_key_side_model",
            )
        ]
        indexes = [
            models.Index(fields=["model_version", "category"], name="vis_refemb_model_cat_idx"),
        ]
        ordering = ["reference_key", "side"]


class IdentificationFallbackEvent(models.Model):
    """Aggregate-safe telemetry event recording why identification/appraisal escalated.

    Deliberately excludes images, user/workspace identifiers, serial numbers, and cert numbers.
    """

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    resolving_stage = models.CharField(max_length=32, db_index=True)
    escalation_reasons = models.JSONField(default=list, blank=True)
    category = models.CharField(max_length=24, blank=True, default="", db_index=True)
    resolved_issue_id = models.CharField(max_length=128, blank=True, default="")
    best_candidate_type = models.CharField(max_length=128, blank=True, default="", db_index=True)
    missing_fields = models.JSONField(default=list, blank=True)
    corpus_grounded = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["created_at", "category"], name="vis_fb_created_cat_idx"),
        ]


class IdentificationFallbackDailyRollup(models.Model):
    """Daily aggregated fallback counts for ranked coverage backlog reporting."""

    day = models.DateField(db_index=True)
    category = models.CharField(max_length=24, blank=True, default="")
    resolving_stage = models.CharField(max_length=32, default="")
    reason = models.CharField(max_length=64, default="")
    missing_field = models.CharField(max_length=64, default="")
    event_count = models.PositiveIntegerField(default=0)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["day", "category", "resolving_stage", "reason", "missing_field"],
                name="uniq_vis_fb_daily_rollup",
            )
        ]
        ordering = ["-day", "-event_count"]


class VisualIndexRelease(models.Model):
    """Immutable versioned visual reference index release supporting atomic activation/rollback."""

    class Status(models.TextChoices):
        BUILDING = "BUILDING", "Building"
        ACTIVE = "ACTIVE", "Active"
        RETIRED = "RETIRED", "Retired"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    version = models.CharField(max_length=64, unique=True)
    model_version = models.CharField(max_length=64, db_index=True)
    corpus_version = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.BUILDING, db_index=True)
    item_count = models.PositiveIntegerField(default=0)
    manifest_sha256 = models.CharField(max_length=64, blank=True, default="")
    coverage_summary = models.JSONField(default=dict, blank=True)
    activated_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]



