"""Insurance compliance computation and packet / step-up builders."""

from __future__ import annotations

import csv
import io
import logging
import zipfile
from datetime import date, timedelta
from decimal import Decimal
from pathlib import Path
from typing import Any

from django.db.models import Q
from django.utils import timezone

from apps.catalog.models import CollectionItem, ItemPhoto
from apps.valuation.models import SpotPriceSnapshot, VaultValuationSnapshot

from .models import EstateContactSheet, InsurancePolicyProfile
from .pdf import build_executor_guide_pdf, build_schedule_summary_pdf

logger = logging.getLogger(__name__)


def get_or_create_insurance_profile(workspace) -> InsurancePolicyProfile:
    profile, created = InsurancePolicyProfile.objects.get_or_create(workspace=workspace)
    if created:
        profile.apply_carrier_defaults()
        profile.save(update_fields=["itemization_threshold", "updated_at"])
    return profile


def get_or_create_estate_contacts(workspace) -> EstateContactSheet:
    sheet, _ = EstateContactSheet.objects.get_or_create(workspace=workspace)
    return sheet


def _item_market(item: CollectionItem) -> Decimal:
    return item.total_market_value


def compute_compliance(workspace, profile: InsurancePolicyProfile | None = None) -> dict[str, Any]:
    profile = profile or get_or_create_insurance_profile(workspace)
    items = list(
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.SOLD)
        .exclude(status=CollectionItem.Status.WISHLIST)
        .select_related("container")
    )
    threshold = profile.itemization_threshold
    scheduled = []
    for item in items:
        mv = _item_market(item)
        if mv >= threshold:
            scheduled.append(
                {
                    "id": str(item.id),
                    "title": item.title,
                    "cert_number": item.cert_number,
                    "market_value": str(mv),
                    "purchase_date": item.purchase_date.isoformat() if item.purchase_date else None,
                    "needs_schedule": True,
                    "has_cert": bool(item.cert_number),
                    "has_receipt_photo": ItemPhoto.objects.filter(
                        item=item, label=ItemPhoto.Label.RECEIPT
                    ).exists(),
                }
            )
    scheduled_total = sum((Decimal(r["market_value"]) for r in scheduled), Decimal("0.00"))
    coverage_gap = (scheduled_total - profile.policy_limit).quantize(Decimal("0.01"))
    if coverage_gap < 0:
        coverage_gap = Decimal("0.00")

    alert_days = profile.acquisition_alert_days or 30
    cutoff = timezone.now().date() - timedelta(days=alert_days)
    acquisition_flags = []
    for item in items:
        if item.purchase_date and item.purchase_date >= cutoff:
            mv = _item_market(item)
            acquisition_flags.append(
                {
                    "id": str(item.id),
                    "title": item.title,
                    "purchase_date": item.purchase_date.isoformat(),
                    "market_value": str(mv),
                    "alert_days": alert_days,
                    "scheduling_flag": mv >= threshold,
                }
            )

    return {
        "carrier_preset": profile.carrier_preset,
        "policy_limit": str(profile.policy_limit),
        "itemization_threshold": str(profile.itemization_threshold),
        "policy_number": profile.policy_number,
        "carrier_name": profile.carrier_name,
        "notes": profile.notes,
        "acquisition_alert_days": profile.acquisition_alert_days,
        "scheduled_items": scheduled,
        "scheduled_total": str(scheduled_total.quantize(Decimal("0.01"))),
        "coverage_gap": str(coverage_gap),
        "acquisition_flags": acquisition_flags,
    }


def _tier_split(workspace) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    items = (
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.SOLD)
        .exclude(status=CollectionItem.Status.WISHLIST)
        .select_related("container")
    )
    tier1: list[dict[str, Any]] = []
    tier2: list[dict[str, Any]] = []
    for item in items:
        loc = ""
        if item.container_id:
            loc = f"{item.container.name}"
            if item.container.location_notes:
                loc = f"{loc} ({item.container.location_notes})"
        row = {
            "title": item.title,
            "market_value": str(_item_market(item)),
            "cert_number": item.cert_number,
            "location": loc,
            "collectibility_tier": item.collectibility_tier,
        }
        if item.collectibility_tier == CollectionItem.CollectibilityTier.BULLION:
            tier1.append(row)
        else:
            tier2.append(row)
    return tier1, tier2


def build_insurance_packet_zip(workspace, profile: InsurancePolicyProfile | None = None) -> bytes:
    profile = profile or get_or_create_insurance_profile(workspace)
    compliance = compute_compliance(workspace, profile)
    contacts = get_or_create_estate_contacts(workspace)
    tier1, tier2 = _tier_split(workspace)
    contact_dict = {
        "spouse_name": contacts.spouse_name,
        "spouse_phone": contacts.spouse_phone,
        "spouse_email": contacts.spouse_email,
        "executor_name": contacts.executor_name,
        "executor_phone": contacts.executor_phone,
        "executor_email": contacts.executor_email,
        "attorney_name": contacts.attorney_name,
        "attorney_phone": contacts.attorney_phone,
        "attorney_email": contacts.attorney_email,
        "cpa_name": contacts.cpa_name,
        "cpa_phone": contacts.cpa_phone,
        "cpa_email": contacts.cpa_email,
        "trusted_lcs_name": contacts.trusted_lcs_name,
        "trusted_lcs_phone": contacts.trusted_lcs_phone,
        "trusted_lcs_notes": contacts.trusted_lcs_notes,
        "additional_instructions": contacts.additional_instructions,
    }
    schedule_pdf = build_schedule_summary_pdf(
        carrier=profile.get_carrier_preset_display(),
        threshold=profile.itemization_threshold,
        policy_limit=profile.policy_limit,
        coverage_gap=Decimal(compliance["coverage_gap"]),
        scheduled_rows=compliance["scheduled_items"],
        acquisition_flags=compliance["acquisition_flags"],
    )
    guide_pdf = build_executor_guide_pdf(
        contacts=contact_dict,
        bullion_floor_pct=contacts.bullion_floor_pct_of_spot,
        tier1=tier1,
        tier2=tier2,
    )

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("00_Schedule_Summary.pdf", schedule_pdf)
        zf.writestr("Spouse_Executor_Liquidation_Guide.pdf", guide_pdf)
        # Path-safe photo / receipt bundling
        photos = (
            ItemPhoto.objects.filter(item__workspace=workspace)
            .exclude(item__status=CollectionItem.Status.SOLD)
            .select_related("item")
        )
        used_names: set[str] = set()
        for photo in photos:
            if not photo.image:
                continue
            raw_name = Path(photo.image.name).name
            safe = "".join(c if c.isalnum() or c in "._-" else "_" for c in raw_name)[:80]
            if not safe:
                safe = f"{photo.id}.bin"
            folder = f"photos/{photo.item_id}"
            candidate = f"{folder}/{safe}"
            n = 1
            while candidate in used_names:
                candidate = f"{folder}/{n}_{safe}"
                n += 1
            used_names.add(candidate)
            try:
                with photo.image.open("rb") as fh:
                    zf.writestr(candidate, fh.read())
            except Exception:  # nosec B112
                logger.debug("Skipping unreadable photo in insurance zip", exc_info=True)
                continue
        zf.writestr(
            "manifest.json",
            __import__("json").dumps(
                {
                    "generated_at": timezone.now().isoformat(),
                    "scheduled_count": len(compliance["scheduled_items"]),
                    "coverage_gap": compliance["coverage_gap"],
                }
            ),
        )
    return buf.getvalue()


def build_step_up_basis_report(workspace, valuation_date: date) -> tuple[bytes, bytes]:
    """Return (pdf_bytes, csv_bytes) for Date-of-Death step-up FMV report."""
    vault = (
        VaultValuationSnapshot.objects.filter(workspace=workspace, snapshot_date__lte=valuation_date)
        .order_by("-snapshot_date")
        .first()
    )
    spots = {}
    for metal in ("GOLD", "SILVER", "PLATINUM", "PALLADIUM"):
        snap = (
            SpotPriceSnapshot.objects.filter(metal_type=metal, fetched_at__date__lte=valuation_date)
            .order_by("-fetched_at")
            .first()
        )
        if snap:
            spots[metal] = snap.price_usd_per_troy_oz

    items = list(
        CollectionItem.objects.filter(workspace=workspace)
        .exclude(status=CollectionItem.Status.WISHLIST)
        .filter(Q(sold_date__isnull=True) | Q(sold_date__gte=valuation_date))
    )

    rows = []
    total_fmv = Decimal("0.00")
    for item in items:
        fmv = item.total_market_value
        if vault and vault.total_market_value and vault.snapshot_date == valuation_date:
            # Prefer item market value; vault used as roll-up check
            pass
        if item.metal_type in spots and item.fine_troy_oz:
            melt = (item.fine_troy_oz * spots[item.metal_type] * item.quantity).quantize(Decimal("0.01"))
            # Use greater of market or melt as conservative FMV floor for bullion
            if item.collectibility_tier == CollectionItem.CollectibilityTier.BULLION:
                fmv = max(fmv, melt)
        rows.append(
            {
                "title": item.title,
                "cert_number": item.cert_number,
                "purchase_price": str(item.purchase_price or ""),
                "fmv": str(fmv.quantize(Decimal("0.01"))),
                "metal_type": item.metal_type,
            }
        )
        total_fmv += fmv.quantize(Decimal("0.01"))

    # CSV
    csv_buf = io.StringIO()
    writer = csv.DictWriter(
        csv_buf, fieldnames=["title", "cert_number", "purchase_price", "fmv", "metal_type"]
    )
    writer.writeheader()
    for row in rows:
        writer.writerow(row)
    csv_bytes = csv_buf.getvalue().encode("utf-8")

    # Minimal PDF
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer

    pdf_buf = io.BytesIO()
    doc = SimpleDocTemplate(pdf_buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch)
    styles = getSampleStyleSheet()
    story = [
        Paragraph("Date-of-Death Step-Up Cost Basis Report", styles["Heading1"]),
        Paragraph(f"Valuation date: {valuation_date.isoformat()}", styles["Normal"]),
        Paragraph(
            f"Vault snapshot total: "
            f"${vault.total_market_value if vault else 'n/a'} "
            f"(as of {vault.snapshot_date if vault else 'n/a'})",
            styles["Normal"],
        ),
        Paragraph(f"Itemized FMV total: ${total_fmv:,.2f}", styles["Normal"]),
        Spacer(1, 12),
    ]
    for row in rows[:200]:
        story.append(
            Paragraph(
                f"• {row['title']} — FMV ${row['fmv']} (cost basis was ${row['purchase_price'] or 'n/a'})",
                styles["Normal"],
            )
        )
    doc.build(story)
    return pdf_buf.getvalue(), csv_bytes
