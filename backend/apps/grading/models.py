from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


class GradingSubmissionBatch(models.Model):
    class Service(models.TextChoices):
        PCGS = "PCGS", "PCGS"
        NGC = "NGC", "NGC"
        CACG = "CACG", "CAC Grading"
        ANACS = "ANACS", "ANACS"
        PMG = "PMG", "PMG"
        PCGS_BANKNOTE = "PCGS_BANKNOTE", "PCGS Banknote"
        PSA = "PSA", "PSA"
        BGS = "BGS", "BGS"
        CGC = "CGC", "CGC"
        SGC = "SGC", "SGC"
        OTHER = "OTHER", "Other"

    class Status(models.TextChoices):
        DRAFT = "DRAFT", "Draft"
        READY = "READY", "Ready to ship"
        SHIPPED = "SHIPPED", "Shipped"
        AT_SERVICE = "AT_SERVICE", "At grading service"
        RETURNED = "RETURNED", "Returned"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="grading_batches")
    service = models.CharField(max_length=16, choices=Service.choices)
    submission_number = models.CharField(max_length=64, blank=True, default="")
    tier_name = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.DRAFT)
    shipped_date = models.DateField(null=True, blank=True)
    expected_return_date = models.DateField(null=True, blank=True)
    shipping_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    insurance_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    handling_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    notes = models.TextField(blank=True, default="")
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class GradingSubmissionLine(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        SUBMITTED = "SUBMITTED", "Submitted"
        GRADED = "GRADED", "Graded"
        RETURNED = "RETURNED", "Returned"
        REJECTED = "REJECTED", "Rejected"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(GradingSubmissionBatch, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(CollectionItem, on_delete=models.CASCADE, related_name="grading_lines")
    declared_value = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    grading_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    variety_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    crossover_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    returned_grade = models.CharField(max_length=32, blank=True, default="")
    returned_cert_number = models.CharField(max_length=64, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PENDING)
    allocated_batch_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
        constraints = [
            models.UniqueConstraint(fields=["batch", "item"], name="uniq_grading_batch_item")
        ]
