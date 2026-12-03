from __future__ import annotations

import uuid
from decimal import Decimal

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem

CANONICAL_SKUS = (
    ("ASE_1OZ", "1 oz American Silver Eagle"),
    ("AGE_1OZ", "1 oz American Gold Eagle"),
    ("BUFFALO_1OZ", "1 oz Gold Buffalo"),
    ("SILVER_10OZ_BAR", "10 oz Silver Bar"),
    ("JUNK_90_10FV", "90% Junk Silver $10 Face"),
    ("MAPLE_1OZ_AG", "1 oz Silver Maple"),
    ("KRUGERRAND_1OZ", "1 oz Krugerrand"),
)


class DealerPriceOffer(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    dealer_name = models.CharField(max_length=120)
    canonical_sku = models.CharField(max_length=32, db_index=True)
    metal_type = models.CharField(max_length=16)
    fine_ozt = models.DecimalField(max_digits=12, decimal_places=4)
    ask_price_cash = models.DecimalField(max_digits=12, decimal_places=2)
    ask_price_card = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    spot_price = models.DecimalField(max_digits=12, decimal_places=4)
    premium_per_ozt = models.DecimalField(max_digits=12, decimal_places=4)
    premium_pct = models.DecimalField(max_digits=8, decimal_places=4)
    in_stock = models.BooleanField(default=True)
    affiliate_url = models.URLField(max_length=500, blank=True, default="")
    fetched_at = models.DateTimeField(db_index=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["premium_per_ozt", "ask_price_cash"]
        indexes = [models.Index(fields=["canonical_sku", "premium_per_ozt"])]


class DealAlertRule(models.Model):
    class Metric(models.TextChoices):
        PREMIUM_USD = "PREMIUM_USD", "$/ozt over spot"
        PREMIUM_PCT = "PREMIUM_PCT", "% over spot"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="deal_alert_rules")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deal_alert_rules")
    canonical_sku = models.CharField(max_length=32)
    metric = models.CharField(max_length=16, choices=Metric.choices, default=Metric.PREMIUM_PCT)
    max_value = models.DecimalField(max_digits=12, decimal_places=4)
    is_active = models.BooleanField(default=True)
    last_triggered_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]


class VerifiedDealerListing(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(
        Workspace, null=True, blank=True, on_delete=models.SET_NULL, related_name="dealer_listings"
    )
    business_name = models.CharField(max_length=160)
    city = models.CharField(max_length=80)
    state = models.CharField(max_length=2)
    postal_code = models.CharField(max_length=16)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True)
    specialties = models.JSONField(default=list, blank=True)
    hours = models.CharField(max_length=200, blank=True, default="")
    buyback_spread_note = models.CharField(max_length=200, blank=True, default="")
    is_verified = models.BooleanField(default=False)
    accepts_quotes = models.BooleanField(default=True)
    claimed_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["business_name"]
        indexes = [models.Index(fields=["state", "postal_code"])]


class LiquidityQuoteRequest(models.Model):
    class QuoteType(models.TextChoices):
        BUYBACK = "BUYBACK", "Cash buyback"
        CONSIGNMENT = "CONSIGNMENT", "Auction consignment"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open"
        QUOTED = "QUOTED", "Quotes received"
        ACCEPTED = "ACCEPTED", "Accepted"
        EXPIRED = "EXPIRED", "Expired"
        CANCELLED = "CANCELLED", "Cancelled"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="liquidity_quote_requests")
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="+")
    item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="liquidity_quotes"
    )
    quote_type = models.CharField(max_length=16, choices=QuoteType.choices)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.OPEN)
    # Anonymized snapshot — never store owner PII / container / address here.
    item_snapshot = models.JSONField(default=dict)
    notes = models.CharField(max_length=300, blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    expires_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]


class LiquidityQuoteResponse(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    request = models.ForeignKey(LiquidityQuoteRequest, on_delete=models.CASCADE, related_name="responses")
    partner = models.ForeignKey(
        VerifiedDealerListing, null=True, blank=True, on_delete=models.SET_NULL, related_name="quote_responses"
    )
    partner_name = models.CharField(max_length=160)
    offered_amount = models.DecimalField(max_digits=12, decimal_places=2)
    fee_terms = models.CharField(max_length=300, blank=True, default="")
    expires_at = models.DateTimeField(null=True, blank=True)
    is_accepted = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-offered_amount"]
