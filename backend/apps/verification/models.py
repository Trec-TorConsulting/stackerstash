from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem, ItemPhoto


class PhysicalVerificationLog(models.Model):
    """Persisted physical verification provenance for a collection item."""

    class Method(models.TextChoices):
        ACOUSTIC_PING = "ACOUSTIC_PING", "Acoustic Ping"
        SPECIFIC_GRAVITY = "SPECIFIC_GRAVITY", "Specific Gravity"
        BLE_SCALE = "BLE_SCALE", "BLE Scale"
        SIGMA = "SIGMA", "Sigma Metalytics"
        XRF = "XRF", "XRF Analyzer"
        MANUAL = "MANUAL", "Manual / Visual"
        OTHER = "OTHER", "Other"

    class SgMethod(models.TextChoices):
        TARED_WATER_CUP = "TARED_WATER_CUP", "Tared Water Cup"
        SUSPENDED_WEIGHT = "SUSPENDED_WEIGHT", "Suspended Weight"

    class Outcome(models.TextChoices):
        PASSED = "PASSED", "Passed"
        WARNING = "WARNING", "Warning"
        FAILED = "FAILED", "Failed"
        INCONCLUSIVE = "INCONCLUSIVE", "Inconclusive"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, on_delete=models.CASCADE, related_name="physical_verifications"
    )
    item = models.ForeignKey(
        CollectionItem, on_delete=models.CASCADE, related_name="physical_verifications"
    )
    method = models.CharField(max_length=24, choices=Method.choices, default=Method.MANUAL)
    passed = models.BooleanField(default=True)
    outcome = models.CharField(
        max_length=16,
        choices=Outcome.choices,
        default=Outcome.PASSED,
    )
    notes = models.TextField(blank=True, default="")
    measured_weight_g = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    measured_diameter_mm = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    measured_thickness_mm = models.DecimalField(max_digits=10, decimal_places=3, null=True, blank=True)
    measured_sg = models.DecimalField(max_digits=8, decimal_places=4, null=True, blank=True)
    dry_weight_g = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    wet_weight_g = models.DecimalField(max_digits=12, decimal_places=4, null=True, blank=True)
    sg_method = models.CharField(
        max_length=20,
        choices=SgMethod.choices,
        default=SgMethod.TARED_WATER_CUP,
    )
    magnetic_response = models.CharField(
        max_length=24,
        choices=CollectionItem.MagneticResponse.choices,
        default=CollectionItem.MagneticResponse.UNKNOWN,
    )
    resonance_hz = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    f1_hz = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    f2_hz = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    f3_hz = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    reed_count_measured = models.PositiveSmallIntegerField(null=True, blank=True)
    evaluated_tolerance_details = models.JSONField(default=dict, blank=True)
    sigma_reading = models.CharField(max_length=120, blank=True, default="")
    xrf_composition = models.JSONField(default=dict, blank=True)
    evidence_photo = models.ForeignKey(
        ItemPhoto,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="verification_logs",
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="physical_verification_logs",
    )
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [
            models.Index(fields=["item", "passed"], name="ver_log_item_passed_idx"),
            models.Index(fields=["workspace", "-created_at"], name="ver_log_ws_created_idx"),
        ]

    def __str__(self) -> str:
        return f"{self.item_id} {self.method} ({'pass' if self.passed else 'fail'})"
