"""IRS Form 8949 CSV and Schedule D-style PDF packet generation."""

from __future__ import annotations

import csv
import io
from decimal import Decimal
from xml.sax.saxutils import escape

from config.csv_safety import csv_safe_cell

from .calc import TAX_DISCLAIMER, TERM_LONG, TERM_SHORT, TERM_UNKNOWN, money, term_label
from .models import LotAllocation

FORM_8949_COLUMNS = [
    "Description of Property",
    "Date Acquired",
    "Date Sold or Disposed",
    "Proceeds (Sales Price)",
    "Cost or Other Basis",
    "Adjustment Code",
    "Amount of Adjustment",
    "Gain or (Loss)",
    "Term (Short/Long)",
    "Collectible 28% Flag",
]


def _fmt_date(value) -> str:
    return value.strftime("%m/%d/%Y") if value else ""


def _fmt_money(value: Decimal) -> str:
    return f"{money(value):.2f}"


def form_8949_rows(allocations) -> list[list[str]]:
    rows: list[list[str]] = []
    for alloc in allocations:
        fees = money(alloc.selling_fees)
        description = f"{alloc.quantity} x {alloc.disposition.description}"
        if alloc.basis_unknown:
            description += " [cost basis unknown]"
        rows.append(
            [
                description,
                _fmt_date(alloc.acquired_date),
                _fmt_date(alloc.disposition.disposed_date),
                _fmt_money(alloc.proceeds),
                _fmt_money(alloc.cost_basis),
                "E" if fees else "",
                _fmt_money(-fees) if fees else "",
                _fmt_money(alloc.gain_loss),
                term_label(alloc.term),
                "Y" if alloc.is_collectible_28 else "N",
            ]
        )
    return rows


def build_form_8949_csv(allocations) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(FORM_8949_COLUMNS)
    for row in form_8949_rows(allocations):
        writer.writerow([csv_safe_cell(cell) for cell in row])
    return buf.getvalue()


def _totals(allocations: list[LotAllocation]) -> dict[str, dict[str, Decimal]]:
    totals = {
        key: {"proceeds": Decimal("0"), "cost_basis": Decimal("0"), "adjustment": Decimal("0"), "gain": Decimal("0")}
        for key in (TERM_SHORT, TERM_LONG, TERM_UNKNOWN)
    }
    for alloc in allocations:
        bucket = totals[alloc.term]
        bucket["proceeds"] += alloc.proceeds
        bucket["cost_basis"] += alloc.cost_basis
        bucket["adjustment"] -= alloc.selling_fees
        bucket["gain"] += alloc.gain_loss
    return totals


def build_schedule_d_pdf(allocations, *, year: int, summary: dict | None = None) -> bytes:
    """Schedule D summary (short / long-term collectibles) followed by Form 8949 detail rows."""
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import landscape, letter
    from reportlab.lib.styles import getSampleStyleSheet
    from reportlab.lib.units import inch
    from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table

    allocations = list(allocations)
    styles = getSampleStyleSheet()
    buf = io.BytesIO()
    doc = SimpleDocTemplate(
        buf,
        pagesize=landscape(letter),
        leftMargin=0.5 * inch,
        rightMargin=0.5 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
        title=f"Stackers Stash Form 8949 / Schedule D {year}",
        author="Stackers Stash",
    )
    story = [
        Paragraph(f"Form 8949 / Schedule D Summary - Tax Year {year}", styles["Title"]),
        Paragraph(
            "Collectibles (IRC 408(m)): coins, bullion, paper currency and other tangible collectibles.",
            styles["Normal"],
        ),
        Spacer(1, 0.15 * inch),
    ]

    totals = _totals(allocations)
    summary_rows = [["Category", "Proceeds", "Cost or Other Basis", "Adjustments", "Gain or (Loss)"]]
    labels = {
        TERM_SHORT: "Short-Term (ordinary income)",
        TERM_LONG: "Long-Term 28% Collectibles",
        TERM_UNKNOWN: "UNKNOWN_TERM (Verify Date)",
    }
    for key in (TERM_SHORT, TERM_LONG, TERM_UNKNOWN):
        t = totals[key]
        summary_rows.append(
            [
                labels[key],
                _fmt_money(t["proceeds"]),
                _fmt_money(t["cost_basis"]),
                _fmt_money(t["adjustment"]),
                _fmt_money(t["gain"]),
            ]
        )
    summary_rows.append(
        [
            "Total",
            _fmt_money(sum((t["proceeds"] for t in totals.values()), Decimal("0"))),
            _fmt_money(sum((t["cost_basis"] for t in totals.values()), Decimal("0"))),
            _fmt_money(sum((t["adjustment"] for t in totals.values()), Decimal("0"))),
            _fmt_money(sum((t["gain"] for t in totals.values()), Decimal("0"))),
        ]
    )
    summary_table = Table(summary_rows, hAlign="LEFT")
    summary_table.setStyle(_table_style(colors, bold_last_row=True))
    story += [summary_table, Spacer(1, 0.15 * inch)]

    if summary:
        est = summary["estimated_tax"]
        story.append(
            Paragraph(
                f"Estimated tax (marginal rate {Decimal(summary['marginal_rate']) * 100:.1f}%, "
                f"NIIT {'on' if summary['niit_enabled'] else 'off'}): "
                f"income tax ${_fmt_money(est['short_term_tax'] + est['long_term_tax'])}, "
                f"NIIT ${_fmt_money(est['niit'])}, total ${_fmt_money(est['total'])}.",
                styles["Normal"],
            )
        )
        story.append(Spacer(1, 0.1 * inch))

    detail_rows = [FORM_8949_COLUMNS] + form_8949_rows(allocations)
    if len(detail_rows) == 1:
        story.append(Paragraph("No dispositions recorded for this tax year.", styles["Normal"]))
    else:
        body = styles["BodyText"]
        body.fontSize = 7
        body.leading = 8
        wrapped = [[Paragraph(escape(str(c)), body) for c in row] for row in detail_rows]
        detail = Table(wrapped, repeatRows=1, colWidths=[2.3 * inch, 0.8 * inch, 0.8 * inch, 0.9 * inch,
                                                         0.9 * inch, 0.6 * inch, 0.8 * inch, 0.9 * inch,
                                                         1.0 * inch, 0.6 * inch])
        detail.setStyle(_table_style(colors))
        story.append(detail)

    story += [Spacer(1, 0.2 * inch), Paragraph(TAX_DISCLAIMER, styles["Italic"])]
    doc.build(story)
    return buf.getvalue()


def _table_style(colors, *, bold_last_row: bool = False):
    from reportlab.platypus import TableStyle

    cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1f2937")),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTSIZE", (0, 0), (-1, -1), 8),
        ("GRID", (0, 0), (-1, -1), 0.25, colors.grey),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
    ]
    if bold_last_row:
        cmds.append(("FONTNAME", (0, -1), (-1, -1), "Helvetica-Bold"))
    return TableStyle(cmds)
