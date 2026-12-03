from __future__ import annotations

import uuid

from django.conf import settings
from django.db import models

from apps.accounts.models import Workspace
from apps.catalog.models import CollectionItem


class DealerDeskSettings(models.Model):
    """Per-vault Buy Desk configuration: payout percentages, default police hold and retention."""

    workspace = models.OneToOneField(Workspace, on_delete=models.CASCADE, related_name="dealer_settings")
    payout_pcts = models.JSONField(default=dict, blank=True)
    default_hold_days = models.PositiveSmallIntegerField(default=14)
    id_retention_days = models.PositiveIntegerField(null=True, blank=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self) -> str:
        return f"Dealer settings {self.workspace_id}"


class CustomerProfile(models.Model):
    """Workspace-scoped buyer / seller / consignor / wholesale counterparty."""

    class CustomerType(models.TextChoices):
        BUYER = "BUYER", "Buyer"
        SELLER = "SELLER", "Seller"
        CONSIGNOR = "CONSIGNOR", "Consignor"
        WHOLESALE = "WHOLESALE", "Wholesale Dealer"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="dealer_customers")
    name = models.CharField(max_length=200)
    phone = models.CharField(max_length=40, blank=True, default="")
    email = models.CharField(max_length=254, blank=True, default="")
    customer_type = models.CharField(max_length=12, choices=CustomerType.choices, default=CustomerType.BUYER)
    dl_number_last4 = models.CharField(max_length=4, blank=True, default="")
    id_photo_path = models.CharField(max_length=255, blank=True, default="")
    id_metadata = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        indexes = [models.Index(fields=["workspace", "customer_type"])]

    def __str__(self) -> str:
        return f"{self.name} ({self.customer_type})"


class ResaleCertificate(models.Model):
    """State resale tax-exempt certificate attached to a CRM customer."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="resale_certificates")
    customer = models.ForeignKey(CustomerProfile, on_delete=models.CASCADE, related_name="certificates")
    state_code = models.CharField(max_length=2)
    cert_number = models.CharField(max_length=64)
    document_path = models.CharField(max_length=255, blank=True, default="")
    expires_at = models.DateField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["expires_at", "created_at"]
        indexes = [models.Index(fields=["workspace", "expires_at"])]

    def __str__(self) -> str:
        return f"{self.state_code} {self.cert_number}"


class BuyTicket(models.Model):
    """Over-the-counter purchase from a seller with ID capture and a police hold."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="buy_tickets")
    customer = models.ForeignKey(
        CustomerProfile, null=True, blank=True, on_delete=models.SET_NULL, related_name="buy_tickets"
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    subtotal = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    trade_in_offset = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    total_payout = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    payment_method = models.CharField(max_length=40, blank=True, default="")
    hold_days = models.PositiveSmallIntegerField(default=0)
    hold_until = models.DateTimeField(null=True, blank=True)
    signature_path = models.CharField(max_length=255, blank=True, default="")
    id_photo_path = models.CharField(max_length=255, blank=True, default="")
    id_metadata = models.JSONField(default=dict, blank=True)
    spot_snapshot = models.JSONField(default=dict, blank=True)
    notes = models.TextField(blank=True, default="")
    id_purged_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "-created_at"])]

    def __str__(self) -> str:
        return f"BuyTicket {self.id} ${self.total_payout}"


class BuyTicketLine(models.Model):
    """One priced line on a Buy Ticket and the vault item it created."""

    class Kind(models.TextChoices):
        SCRAP_GOLD = "SCRAP_GOLD", "Scrap Gold"
        STERLING = "STERLING", "Sterling (.925)"
        JUNK_SILVER = "JUNK_SILVER", "Junk Silver"
        BULLION = "BULLION", "Bullion"
        SLAB = "SLAB", "Slabbed Coin"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    ticket = models.ForeignKey(BuyTicket, on_delete=models.CASCADE, related_name="lines")
    item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="buy_ticket_lines"
    )
    position = models.PositiveSmallIntegerField(default=0)
    kind = models.CharField(max_length=16, choices=Kind.choices)
    description = models.CharField(max_length=300, blank=True, default="")
    payout_pct = models.DecimalField(max_digits=7, decimal_places=2, null=True, blank=True)
    base_value = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    payout = models.DecimalField(max_digits=14, decimal_places=2, default=0)
    detail = models.JSONField(default=dict, blank=True)

    class Meta:
        ordering = ["position", "id"]


class ConsignmentAgreement(models.Model):
    """Consignment-In: dealer sells a consignor's item for a % split or flat fee."""

    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        PENDING_SETTLEMENT = "PENDING_SETTLEMENT", "Sold - Pending Settlement"
        SETTLED = "SETTLED", "Settled"
        RETURNED = "RETURNED", "Returned to Consignor"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="consignments")
    customer = models.ForeignKey(CustomerProfile, on_delete=models.PROTECT, related_name="consignments")
    item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="consignments"
    )
    item_title = models.CharField(max_length=200, blank=True, default="")
    commission_pct = models.DecimalField(max_digits=6, decimal_places=2, null=True, blank=True)
    flat_fee = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    reserve_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    sale_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    sold_at = models.DateTimeField(null=True, blank=True)
    dealer_commission = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    net_due_consignor = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    settled_at = models.DateTimeField(null=True, blank=True)
    settlement_method = models.CharField(max_length=40, blank=True, default="")
    settlement_reference = models.CharField(max_length=120, blank=True, default="")
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "status"])]

    def __str__(self) -> str:
        return f"Consignment {self.item_title} ({self.status})"


class MemoOutRecord(models.Model):
    """Dealer Memo-Out: item sent to another dealer on approval, due back (or invoiced) by `due_date`."""

    class Status(models.TextChoices):
        OUT = "OUT", "Out on Memo"
        RETURNED = "RETURNED", "Returned"
        INVOICED = "INVOICED", "Invoiced / Sold"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="memo_outs")
    customer = models.ForeignKey(CustomerProfile, on_delete=models.PROTECT, related_name="memos")
    item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="memo_outs"
    )
    item_title = models.CharField(max_length=200, blank=True, default="")
    memo_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    due_date = models.DateField()
    sight_seen = models.BooleanField(default=False)
    sight_seen_at = models.DateTimeField(null=True, blank=True)
    status = models.CharField(max_length=10, choices=Status.choices, default=Status.OUT)
    returned_at = models.DateTimeField(null=True, blank=True)
    invoiced_at = models.DateTimeField(null=True, blank=True)
    sold_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    notes = models.TextField(blank=True, default="")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["due_date", "-created_at"]
        indexes = [models.Index(fields=["workspace", "status", "due_date"])]

    def __str__(self) -> str:
        return f"Memo {self.item_title} -> {self.customer_id} ({self.status})"


class CustomerWantListItem(models.Model):
    """Structured customer want: matched against newly scanned / bought / imported items."""

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    workspace = models.ForeignKey(Workspace, on_delete=models.CASCADE, related_name="customer_want_lists")
    customer = models.ForeignKey(CustomerProfile, on_delete=models.CASCADE, related_name="want_list_items")
    criteria_json = models.JSONField(default=dict)
    max_price = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)
    is_active = models.BooleanField(default=True)
    notes = models.CharField(max_length=300, blank=True, default="")
    reserved_item = models.ForeignKey(
        CollectionItem, null=True, blank=True, on_delete=models.SET_NULL, related_name="+"
    )
    reserved_at = models.DateTimeField(null=True, blank=True)
    last_matched_at = models.DateTimeField(null=True, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]
        indexes = [models.Index(fields=["workspace", "is_active"])]

    def __str__(self) -> str:
        return f"Want {self.customer_id}: {self.criteria_json}"
