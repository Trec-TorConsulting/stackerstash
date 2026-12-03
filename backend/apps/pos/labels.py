"""Thermal label rendering (ZPL for Zebra, PDF for Rollo / DYMO / Brother). Mirror: `frontend/src/lib/posLabels.ts`.

Both outputs are produced from one declarative layout in 203-dpi dot space so they stay in sync.
"""

from __future__ import annotations

import io
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

from .cipher import encode_cost

DPI = 203

# size key -> (width_in, height_in)
LABEL_SIZES: dict[str, tuple[Decimal, Decimal]] = {
    "SLAB": (Decimal("1.5"), Decimal("0.5")),
    "FLIP": (Decimal("2"), Decimal("2")),
    "TRAY": (Decimal("2.25"), Decimal("1.25")),
}


class LabelError(ValueError):
    pass


@dataclass(frozen=True)
class Element:
    kind: str  # "qr" | "bar" | "text"
    x: int
    y: int
    size: int = 0  # qr module dots | bar height | text height
    field: str = ""
    width: int = 0  # text block width (0 = none)
    lines: int = 1


LAYOUTS: dict[str, list[Element]] = {
    "SLAB": [
        Element("qr", 6, 6, 3),
        Element("text", 100, 8, 22, "title", 195, 1),
        Element("text", 100, 36, 20, "grade_cert"),
        Element("text", 100, 62, 26, "price"),
        Element("text", 230, 66, 20, "cost"),
    ],
    "FLIP": [
        Element("qr", 20, 20, 6),
        Element("text", 200, 24, 30, "title", 190, 2),
        Element("text", 200, 100, 28, "grade"),
        Element("text", 200, 140, 24, "cert"),
        Element("bar", 20, 200, 60),
        Element("text", 20, 300, 56, "price"),
        Element("text", 260, 320, 30, "cost"),
    ],
    "TRAY": [
        Element("qr", 10, 10, 4),
        Element("text", 130, 12, 28, "title", 310, 2),
        Element("text", 130, 80, 24, "grade"),
        Element("text", 130, 110, 22, "cert"),
        Element("text", 10, 190, 48, "price"),
        Element("text", 300, 200, 28, "cost"),
    ],
}


def dims_dots(size: str) -> tuple[int, int]:
    if size not in LABEL_SIZES:
        raise LabelError(f"Unknown label size: {size}")
    w, h = LABEL_SIZES[size]
    return (
        int((w * DPI).to_integral_value(rounding=ROUND_HALF_UP)),
        int((h * DPI).to_integral_value(rounding=ROUND_HALF_UP)),
    )


def format_money(value: Any) -> str:
    if value in (None, ""):
        return ""
    d = Decimal(str(value)).quantize(Decimal("0.01"))
    return f"${d:,.2f}"


def sanitize(text: str) -> str:
    """Strip ZPL control characters and collapse whitespace."""
    return " ".join(str(text or "").replace("^", " ").replace("~", " ").split())


def prepare_fields(data: dict[str, Any], cipher: str | None) -> dict[str, str]:
    """Resolve printable strings; cost is only ever emitted in cipher form."""
    service = data.get("grading_service") or ""
    service = "" if service in ("NONE", "") else service
    grade = " ".join(p for p in (service, data.get("grade") or "") if p)
    cert = f"Cert {data['cert_number']}" if data.get("cert_number") else ""
    cost = ""
    if cipher and data.get("cost") not in (None, ""):
        cost = encode_cost(data["cost"], cipher)
    return {
        "sku": sanitize(data.get("sku", "")),
        "title": sanitize(data.get("title", "")),
        "grade": sanitize(grade),
        "cert": sanitize(cert),
        "grade_cert": sanitize(" ".join(p for p in (grade, data.get("cert_number") or "") if p)),
        "price": format_money(data.get("asking_price")),
        "cost": cost,
    }


def render_zpl(size: str, items: list[dict[str, Any]], *, cipher: str | None, copies: int = 1) -> str:
    """Return a ZPL program with one `^XA..^XZ` label per item."""
    w, h = dims_dots(size)
    copies = max(1, min(int(copies), 99))
    out: list[str] = []
    for data in items:
        f = prepare_fields(data, cipher)
        parts = ["^XA", "^CI28", f"^PW{w}", f"^LL{h}", "^LH0,0"]
        for el in LAYOUTS[size]:
            if el.kind == "qr":
                parts.append(f"^FO{el.x},{el.y}^BQN,2,{el.size}^FDQA,{f['sku']}^FS")
            elif el.kind == "bar":
                parts.append(f"^FO{el.x},{el.y}^BY2^BCN,{el.size},Y,N,N^FD{f['sku']}^FS")
            else:
                val = f[el.field]
                if not val:
                    continue
                block = f"^FB{el.width},{el.lines},0,L" if el.width else ""
                parts.append(f"^FO{el.x},{el.y}^A0N,{el.size},{el.size}{block}^FD{val}^FS")
        parts.append(f"^PQ{copies}")
        parts.append("^XZ")
        out.append("\n".join(parts))
    return "\n".join(out) + "\n"


def render_pdf(size: str, items: list[dict[str, Any]], *, cipher: str | None, copies: int = 1) -> bytes:
    """Return a multi-page PDF (one page per label copy) sized to the label stock."""
    from reportlab.graphics import renderPDF
    from reportlab.graphics.barcode import code128
    from reportlab.graphics.barcode.qr import QrCodeWidget
    from reportlab.graphics.shapes import Drawing
    from reportlab.lib.utils import simpleSplit
    from reportlab.pdfgen import canvas

    w_dots, h_dots = dims_dots(size)
    pt = 72 / DPI
    page_w, page_h = w_dots * pt, h_dots * pt
    buf = io.BytesIO()
    pdf = canvas.Canvas(buf, pagesize=(page_w, page_h))
    pdf.setTitle("Stackers Stash labels")
    copies = max(1, min(int(copies), 99))
    for data in items:
        f = prepare_fields(data, cipher)
        for _ in range(copies):
            for el in LAYOUTS[size]:
                x = el.x * pt
                if el.kind == "qr":
                    widget = QrCodeWidget(f["sku"])
                    x0, y0, x1, y1 = widget.getBounds()
                    side = (x1 - x0)
                    target = el.size * 25 * pt  # approx. 25 modules per symbol
                    drawing = Drawing(target, target, transform=[target / side, 0, 0, target / (y1 - y0), 0, 0])
                    drawing.add(widget)
                    renderPDF.draw(drawing, pdf, x, page_h - el.y * pt - target)
                elif el.kind == "bar":
                    bar = code128.Code128(f["sku"], barHeight=el.size * pt, barWidth=1.1, humanReadable=True)
                    bar.drawOn(pdf, x, page_h - el.y * pt - el.size * pt)
                else:
                    val = f[el.field]
                    if not val:
                        continue
                    font_pt = el.size * pt
                    font = "Helvetica-Bold" if el.field == "price" else "Helvetica"
                    pdf.setFont(font, font_pt)
                    rows = (
                        simpleSplit(val, font, font_pt, el.width * pt)[: el.lines] if el.width else [val]
                    )
                    for i, row in enumerate(rows):
                        pdf.drawString(x, page_h - el.y * pt - font_pt * (i + 1) * 1.05, row)
            pdf.showPage()
    pdf.save()
    return buf.getvalue()
