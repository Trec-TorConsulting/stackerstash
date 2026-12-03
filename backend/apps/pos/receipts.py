"""80 mm thermal / PDF receipt for a completed POS transaction."""

from __future__ import annotations

import io

from reportlab.lib.utils import simpleSplit
from reportlab.pdfgen import canvas

from .models import DealerPosSettings, PosTransaction

RECEIPT_WIDTH = 226.8  # 80 mm in points
MARGIN = 10


def render_receipt_pdf(tx: PosTransaction, cfg: DealerPosSettings) -> bytes:
    lines = list(tx.lines.all())
    rows: list[tuple[str, str, bool]] = []  # (left, right, bold)
    shop = cfg.shop_name or tx.workspace.name
    rows.append((shop, "", True))
    rows.append((tx.synced_at.strftime("%Y-%m-%d %H:%M"), "", False))
    if tx.staff_id:
        rows.append((f"Served by {tx.staff.display_name}", "", False))
    rows.append(("-" * 34, "", False))
    for ln in lines:
        qty = f"{ln.quantity} x " if ln.quantity != 1 else ""
        for chunk in simpleSplit(f"{qty}{ln.description}", "Helvetica", 8, RECEIPT_WIDTH - 70):
            rows.append((chunk, "", False))
        rows[-1] = (rows[-1][0], f"${ln.line_total:,.2f}", False)
    rows.append(("-" * 34, "", False))
    rows.append(("Subtotal", f"${tx.subtotal:,.2f}", False))
    if tx.trade_in_credit:
        rows.append(("Trade-in credit", f"-${tx.trade_in_credit:,.2f}", False))
    rows.append((f"Sales tax ({tx.state_code or 'n/a'})", f"${tx.tax_amount:,.2f}", False))
    if tx.surcharge_amount:
        rows.append(("Card surcharge", f"${tx.surcharge_amount:,.2f}", False))
    rows.append(("TOTAL", f"${tx.total:,.2f}", True))
    for t in tx.tenders_json:
        rows.append((str(t["method"]).title(), f"${float(t['amount']):,.2f}", False))
    if cfg.receipt_footer:
        rows.append(("", "", False))
        for chunk in simpleSplit(cfg.receipt_footer, "Helvetica", 7, RECEIPT_WIDTH - 2 * MARGIN):
            rows.append((chunk, "", False))
    rows.append((f"Ref {str(tx.client_tx_id)[:8].upper()}", "", False))

    height = MARGIN * 2 + 12 * len(rows)
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(RECEIPT_WIDTH, height))
    pdf.setTitle("Receipt")
    y = height - MARGIN - 8
    for left, right, bold in rows:
        pdf.setFont("Helvetica-Bold" if bold else "Helvetica", 8)
        pdf.drawString(MARGIN, y, left)
        if right:
            pdf.drawRightString(RECEIPT_WIDTH - MARGIN, y, right)
        y -= 12
    pdf.save()
    return buf.getvalue()
