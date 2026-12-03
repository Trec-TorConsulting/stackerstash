"""Printable QR sticker PDF/SVG for container tags."""

from __future__ import annotations

import io

from reportlab.graphics.barcode import qr
from reportlab.graphics.shapes import Drawing
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import inch
from reportlab.pdfgen import canvas


def build_container_tag_pdf(*, tag_id: str, deep_link: str, label: str) -> bytes:
    buf = io.BytesIO()
    c = canvas.Canvas(buf, pagesize=letter)
    width, height = letter
    c.setFont("Helvetica-Bold", 14)
    c.drawString(1 * inch, height - 1 * inch, "Stacker Stash Container Tag")
    c.setFont("Helvetica", 10)
    c.drawString(1 * inch, height - 1.3 * inch, label or f"Tag {tag_id}")
    c.drawString(1 * inch, height - 1.55 * inch, deep_link)

    widget = qr.QrCodeWidget(deep_link)
    bounds = widget.getBounds()
    size = 2.2 * inch
    w = bounds[2] - bounds[0]
    h = bounds[3] - bounds[1]
    d = Drawing(size, size, transform=[size / w, 0, 0, size / h, 0, 0])
    d.add(widget)
    from reportlab.graphics import renderPDF

    renderPDF.draw(d, c, 1 * inch, height - 4.2 * inch)
    c.showPage()
    c.save()
    return buf.getvalue()


def build_container_tag_svg(*, deep_link: str, label: str) -> str:
    # Minimal SVG with deep-link text (QR rendered client-side / PDF for print).
    safe_link = (
        deep_link.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
    safe_label = label.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="320" height="180">'
        f'<rect width="100%" height="100%" fill="#fff" stroke="#0f172a"/>'
        f'<text x="16" y="36" font-family="sans-serif" font-size="14">{safe_label}</text>'
        f'<text x="16" y="64" font-family="monospace" font-size="10">{safe_link}</text>'
        f"</svg>"
    )
