from __future__ import annotations

import secrets
import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


def _invite_token() -> str:
    return secrets.token_urlsafe(16)


class GroupSubmissionBatch(models.Model):
    class SplitMode(models.TextChoices):
        PROPORTIONAL_VALUE = "PROPORTIONAL_VALUE", "Proportional by value"
        PER_COIN = "PER_COIN", "Per coin"
        EQUAL = "EQUAL", "Equal split"

    class Status(models.TextChoices):
        PREPPING = "PREPPING", "Prepping"
        SHIPPED = "SHIPPED", "Shipped"
        AT_SERVICE = "AT_SERVICE", "At service"
        RETURNED = "RETURNED", "Returned"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="group_grading_batches")
    organizer = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="organized_group_batches")
    title = models.CharField(max_length=160)
    grading_service = models.CharField(max_length=12, default="PCGS")
    service_tier = models.CharField(max_length=80, blank=True, default="")
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PREPPING)
    split_mode = models.CharField(max_length=20, choices=SplitMode.choices, default=SplitMode.PROPORTIONAL_VALUE)
    shared_shipping_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    shared_insurance_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    invite_token = models.CharField(max_length=48, unique=True, default=_invite_token)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]


class GroupSubmissionEntry(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    batch = models.ForeignKey(GroupSubmissionBatch, on_delete=models.CASCADE, related_name="entries")
    participant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="group_grading_entries")
    source_item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="group_grading_entries"
    )
    title_snapshot = models.CharField(max_length=200)
    declared_value = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    grading_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    allocated_shared_fee = models.DecimalField(max_digits=12, decimal_places=2, default=Decimal("0.00"))
    is_paid = models.BooleanField(default=False)
    result_grade = models.CharField(max_length=32, blank=True, default="")
    result_cert_number = models.CharField(max_length=64, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]


class CustodyCheckpoint(models.Model):
    class Stage(models.TextChoices):
        RECEIVED = "RECEIVED", "Received by organizer"
        PACKED = "PACKED", "Packed"
        SHIPPED = "SHIPPED", "Shipped"
        RETURNED = "RETURNED", "Returned to organizer"
        DELIVERED = "DELIVERED", "Delivered to participant"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    entry = models.ForeignKey(GroupSubmissionEntry, on_delete=models.CASCADE, related_name="custody")
    stage = models.CharField(max_length=12, choices=Stage.choices)
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    photo_path = models.CharField(max_length=255, blank=True, default="")
    notes = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]
