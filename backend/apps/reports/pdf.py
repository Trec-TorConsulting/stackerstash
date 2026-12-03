"""ReportLab PDF builders for insurance schedule and estate liquidation guide."""

from __future__ import annotations

import io
from decimal import Decimal
from typing import Any

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _styles():
    base = getSampleStyleSheet()
    title = ParagraphStyle(
        "ReportTitle",
        parent=base["Heading1"],
        fontSize=16,
        spaceAfter=12,
        textColor=colors.HexColor("#0f172a"),
    )
    body = ParagraphStyle(
        "ReportBody",
        parent=base["Normal"],
        fontSize=10,
        leading=14,
        spaceAfter=6,
    )
    h2 = ParagraphStyle(
        "ReportH2",
        parent=base["Heading2"],
        fontSize=12,
        spaceBefore=10,
        spaceAfter=6,
        textColor=colors.HexColor("#1e293b"),
    )
    return title, body, h2


def build_schedule_summary_pdf(
    *,
    carrier: str,
    threshold: Decimal,
    policy_limit: Decimal,
    coverage_gap: Decimal,
    scheduled_rows: list[dict[str, Any]],
    acquisition_flags: list[dict[str, Any]],
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch)
    title, body, h2 = _styles()
    story: list[Any] = [
        Paragraph("00 — Insurance Schedule Summary", title),
        Paragraph(f"Carrier preset: <b>{carrier}</b>", body),
        Paragraph(f"Policy limit: ${policy_limit:,.2f}", body),
        Paragraph(f"Itemization threshold: ${threshold:,.2f}", body),
        Paragraph(f"Coverage gap (scheduled total − limit): ${coverage_gap:,.2f}", body),
        Paragraph("Scheduled Items Appendix", h2),
    ]
    if not scheduled_rows:
        story.append(Paragraph("No items currently exceed the itemization threshold.", body))
    else:
        data = [["Title", "Cert #", "Market Value", "Purchase Date"]]
        for row in scheduled_rows:
            data.append(
                [
                    str(row.get("title", ""))[:48],
                    str(row.get("cert_number", "") or "—")[:20],
                    f"${Decimal(row['market_value']):,.2f}",
                    str(row.get("purchase_date") or "—"),
                ]
            )
        table = Table(data, colWidths=[2.6 * inch, 1.2 * inch, 1.3 * inch, 1.2 * inch])
        table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#e2e8f0")),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ]
            )
        )
        story.append(table)
    story.append(Paragraph("Acquisition / Coverage Alerts", h2))
    if not acquisition_flags:
        story.append(Paragraph("No recent acquisitions pending carrier notification.", body))
    else:
        for flag in acquisition_flags:
            story.append(
                Paragraph(
                    f"• {flag.get('title')} — purchased {flag.get('purchase_date')} "
                    f"(${Decimal(flag['market_value']):,.2f}) — notify within "
                    f"{flag.get('alert_days')} days.",
                    body,
                )
            )
    doc.build(story)
    return buf.getvalue()


def build_executor_guide_pdf(
    *,
    contacts: dict[str, str],
    bullion_floor_pct: Decimal,
    tier1: list[dict[str, Any]],
    tier2: list[dict[str, Any]],
    spot_qr_url: str = "https://stackerstash.com/spot",
) -> bytes:
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, leftMargin=0.75 * inch, rightMargin=0.75 * inch)
    title, body, h2 = _styles()
    story: list[Any] = [
        Paragraph("Spouse / Executor Liquidation Guide", title),
        Paragraph(
            "This guide splits the vault into liquid bullion (Tier 1) and high-premium "
            "numismatics (Tier 2). Do not take Tier 2 items to pawn shops.",
            body,
        ),
        Paragraph("Trusted Contacts", h2),
    ]
    for label, key in [
        ("Spouse", "spouse"),
        ("Executor", "executor"),
        ("Attorney", "attorney"),
        ("CPA", "cpa"),
        ("Trusted LCS", "trusted_lcs"),
    ]:
        name = contacts.get(f"{key}_name", "") or "—"
        phone = contacts.get(f"{key}_phone", "") or ""
        email = contacts.get(f"{key}_email", "") or contacts.get(f"{key}_notes", "") or ""
        story.append(Paragraph(f"<b>{label}:</b> {name} {phone} {email}".strip(), body))
    if contacts.get("additional_instructions"):
        story.append(Paragraph("Additional instructions", h2))
        story.append(Paragraph(contacts["additional_instructions"], body))

    story.append(Paragraph(f"Tier 1 — Liquid Bullion (never sell below {bullion_floor_pct}% of spot)", h2))
    story.append(
        Paragraph(
            f"Live spot reference (QR / link): <link href='{spot_qr_url}'>{spot_qr_url}</link>",
            body,
        )
    )
    if not tier1:
        story.append(Paragraph("No bullion / melt-driven items on file.", body))
    else:
        for row in tier1:
            loc = row.get("location") or "location unknown"
            story.append(
                Paragraph(
                    f"• {row.get('title')} — ${Decimal(row['market_value']):,.2f} — {loc}",
                    body,
                )
            )

    story.append(Paragraph("Tier 2 — High-Premium Numismatics / Slabs / Cards", h2))
    story.append(
        Paragraph(
            "Obtain at least three bids from reputable dealers or auction houses. "
            "Contact the trusted LCS above before selling.",
            body,
        )
    )
    if not tier2:
        story.append(Paragraph("No high-premium items on file.", body))
    else:
        for row in tier2:
            loc = row.get("location") or "location unknown"
            story.append(
                Paragraph(
                    f"• {row.get('title')} — ${Decimal(row['market_value']):,.2f} — "
                    f"cert {row.get('cert_number') or 'n/a'} — {loc}",
                    body,
                )
            )
    story.append(Spacer(1, 12))
    story.append(
        Paragraph(
            "Generated by Stacker Stash Insurance & Estate Survival Kit.",
            body,
        )
    )
    doc.build(story)
    return buf.getvalue()
