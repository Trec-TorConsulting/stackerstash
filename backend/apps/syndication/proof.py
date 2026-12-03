"""Pillow proof-photo compositor: stamps `u/<username>` + ISO date on a photo or item collage."""

from __future__ import annotations

import io
import math
from datetime import date

from PIL import Image, ImageDraw, ImageFont, ImageOps

MAX_PROOF_WIDTH = 1600
MAX_PROOF_PHOTOS = 12
CELL_SIZE = 640
MAX_COLUMNS = 3
BACKGROUND = (18, 22, 30)
_FONT_CANDIDATES = (
    "DejaVuSans-Bold.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
    "Arial Bold.ttf",
    "arialbd.ttf",
)


def proof_label(username: str, on_date: date) -> str:
    return f"u/{username}  \u2022  {on_date.isoformat()}"


def _load_font(size: int) -> ImageFont.ImageFont | ImageFont.FreeTypeFont:
    for name in _FONT_CANDIDATES:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _collage(images: list[Image.Image]) -> Image.Image:
    if len(images) == 1:
        base = images[0].copy()
        base.thumbnail((MAX_PROOF_WIDTH, MAX_PROOF_WIDTH * 2))
        return base
    cols = min(MAX_COLUMNS, math.ceil(math.sqrt(len(images))))
    rows = math.ceil(len(images) / cols)
    canvas = Image.new("RGB", (cols * CELL_SIZE, rows * CELL_SIZE), BACKGROUND)
    for idx, img in enumerate(images):
        cell = ImageOps.contain(img, (CELL_SIZE - 12, CELL_SIZE - 12))
        x = (idx % cols) * CELL_SIZE + (CELL_SIZE - cell.width) // 2
        y = (idx // cols) * CELL_SIZE + (CELL_SIZE - cell.height) // 2
        canvas.paste(cell, (x, y))
    if canvas.width > MAX_PROOF_WIDTH:
        canvas.thumbnail((MAX_PROOF_WIDTH, MAX_PROOF_WIDTH * 4))
    return canvas


def compose_proof_image(images: list[Image.Image], username: str, on_date: date) -> bytes:
    """Return PNG bytes of a single photo or a collage with a semi-transparent username+date banner."""
    if not images:
        raise ValueError("At least one photo is required to build a proof image.")
    prepared = [ImageOps.exif_transpose(i).convert("RGB") for i in images[:MAX_PROOF_PHOTOS]]
    base = _collage(prepared).convert("RGBA")

    label = proof_label(username, on_date)
    width, height = base.size
    font_size = max(18, width // 22)
    font = _load_font(font_size)
    banner_h = int(font_size * 2.1)

    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)
    draw.rectangle([(0, height - banner_h), (width, height)], fill=(0, 0, 0, 165))
    bbox = draw.textbbox((0, 0), label, font=font)
    text_w, text_h = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = max(8, (width - text_w) // 2)
    ty = height - banner_h + (banner_h - text_h) // 2 - bbox[1]
    draw.text((tx, ty), label, font=font, fill=(255, 255, 255, 245))
    # Faint secondary stamp in the top-left corner makes cropping out the banner less useful.
    small = _load_font(max(14, font_size // 2))
    draw.text((12, 10), label, font=small, fill=(255, 255, 255, 110))

    out = io.BytesIO()
    Image.alpha_composite(base, overlay).convert("RGB").save(out, format="PNG", optimize=True)
    return out.getvalue()
