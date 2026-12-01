from __future__ import annotations

import io
import warnings

from PIL import Image, ImageOps
from pillow_heif import register_heif_opener

ALLOWED_IMAGE_FORMATS = ["JPEG", "PNG", "WEBP", "HEIF"]
MAX_IMAGE_PIXELS = 25_000_000
MAX_IMAGE_EDGE = 8192
MAX_IMAGE_ASPECT_RATIO = 12.0

_DECODERS_CONFIGURED = False


def configure_image_decoders() -> None:
    """Configure PIL and pillow_heif global security limits."""
    global _DECODERS_CONFIGURED
    Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
    warnings.simplefilter("error", Image.DecompressionBombWarning)
    try:
        import pillow_heif

        opts = getattr(pillow_heif, "options", None)
        if opts is not None:
            opts.AUX_IMAGES = False
            opts.DEPTH_IMAGES = False
            opts.THUMBNAILS = False
            opts.DECODE_THREADS = 1
            opts.DISABLE_SECURITY_LIMITS = False
    except Exception as exc:
        import logging

        logging.getLogger(__name__).debug("pillow_heif options unavailable: %s", exc)
    register_heif_opener()
    _DECODERS_CONFIGURED = True


def safe_open_image(
    raw_bytes: bytes,
    *,
    max_edge: int = MAX_IMAGE_EDGE,
    max_aspect_ratio: float = MAX_IMAGE_ASPECT_RATIO,
    draft_max_dimension: int | None = None,
) -> tuple[Image.Image, str]:
    """
    Safely open an image from raw bytes with format allowlist, pre-decode dimension/aspect
    checks, optional JPEG draft downscaling, EXIF orientation normalization, and detachment.
    Returns (image, orig_format).
    """
    if not _DECODERS_CONFIGURED:
        configure_image_decoders()

    if not raw_bytes:
        raise ValueError("Empty image payload.")

    with Image.open(io.BytesIO(raw_bytes), formats=ALLOWED_IMAGE_FORMATS) as opened:
        orig_format = (opened.format or "PNG").upper()
        width, height = opened.size
        if width <= 0 or height <= 0:
            raise ValueError("Invalid image dimensions.")
        if width > max_edge or height > max_edge:
            raise ValueError(f"Image dimensions exceed {max_edge}px limit.")
        if width * height > MAX_IMAGE_PIXELS:
            raise ValueError("Image pixel count exceeds security limit.")
        aspect = max(width, height) / max(1, min(width, height))
        if aspect > max_aspect_ratio:
            raise ValueError("Image aspect ratio exceeds limit.")

        if (
            draft_max_dimension is not None
            and orig_format == "JPEG"
            and max(width, height) > draft_max_dimension
        ):
            opened.draft("RGB", (draft_max_dimension, draft_max_dimension))

        transposed = ImageOps.exif_transpose(opened)
        img = transposed.copy()
        return img, orig_format


def strip_image_metadata(img: Image.Image) -> Image.Image:
    """Return a pixel-identical image copy with all EXIF, GPS, XMP, ICC, and comment metadata stripped."""
    if img.mode == "P":
        clean = img.copy()
        clean.info.clear()
        return clean
    clean = Image.frombytes(img.mode, img.size, img.tobytes())
    clean.info.clear()
    return clean
