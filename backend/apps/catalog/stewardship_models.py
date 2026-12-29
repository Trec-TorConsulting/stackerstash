"""Corpus stewardship models: reports, change proposals, urgent suppressions, and intake feeds."""

from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models


class CorpusCorrectionReport(models.Model):
    """User-submitted correction report visible only to the reporter and operators."""

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"
        MERGED = "MERGED", "Merged"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    reporter = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="corpus_correction_reports",
    )
    record_type = models.CharField(max_length=40, default="ISSUE")
    record_id = models.CharField(max_length=128, db_index=True)
    field_name = models.CharField(max_length=80, blank=True, default="")
    description = models.TextField()
    source_url = models.URLField(max_length=500, blank=True, default="")
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.OPEN, db_index=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_corpus_reports",
    )
    reviewer_note = models.TextField(blank=True, default="")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class CorpusChangeProposal(models.Model):
    """Pending reviewed change from corrections, learned checklists, or scheduled intake feeds."""

    class Kind(models.TextChoices):
        CORRECTION = "CORRECTION", "Correction"
        LEARNED_CHECKLIST = "LEARNED_CHECKLIST", "Learned Checklist"
        INTAKE_FEED = "INTAKE_FEED", "Intake Feed"

    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        APPROVED = "APPROVED", "Approved"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    proposal_kind = models.CharField(max_length=24, choices=Kind.choices, db_index=True)
    source_ref = models.CharField(max_length=160, db_index=True)
    payload_json = models.JSONField(default=dict, blank=True)
    status = models.CharField(max_length=16, choices=Status.choices, default=Status.PENDING, db_index=True)
    reviewer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="reviewed_corpus_proposals",
    )
    reviewer_note = models.TextField(blank=True, default="")
    reviewed_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]


class CorpusSuppression(models.Model):
    """Immediate urgent suppression of a published record or field ahead of the next release."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    record_type = models.CharField(max_length=40, default="ISSUE")
    record_id = models.CharField(max_length=128, db_index=True)
    field_name = models.CharField(max_length=80, blank=True, default="")
    reason = models.TextField()
    suppressed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="corpus_suppressions",
    )
    active = models.BooleanField(default=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class CorpusIntakeFeed(models.Model):
    """Registered periodic intake feed with freshness tracking and review intervals."""

    feed_key = models.CharField(max_length=80, primary_key=True)
    name = models.CharField(max_length=160)
    source_id = models.CharField(max_length=40, blank=True, default="")
    cadence_days = models.PositiveIntegerField(default=30)
    auto_accept = models.BooleanField(default=False)
    last_polled_at = models.DateTimeField(null=True, blank=True)
    last_success_at = models.DateTimeField(null=True, blank=True)
    last_error = models.TextField(blank=True, default="")
    next_review_due = models.DateTimeField(null=True, blank=True, db_index=True)

    class Meta:
        ordering = ["feed_key"]
