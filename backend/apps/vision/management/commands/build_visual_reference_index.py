"""Idempotently populate VisualReferenceEmbedding from a curated reference manifest."""

from __future__ import annotations

import json
import os
from typing import Any
from urllib.parse import urlparse

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from apps.vision.embeddings import (
    clear_embedding_index_cache,
    compute_image_embedding,
    pack_embedding,
)
from apps.vision.models import PublicCertIdentity, VisualReferenceEmbedding
from config.safe_http import create_safe_httpx_client, read_bounded_response

_MAX_IMAGE_BYTES = 10 * 1024 * 1024


def _load_image_bytes(path_or_url: str, *, allow_https: bool = False) -> bytes | None:
    target = (path_or_url or "").strip()
    if not target:
        return None
    if os.path.isfile(target):
        with open(target, "rb") as fh:
            data = fh.read(_MAX_IMAGE_BYTES + 1)
        return data if 0 < len(data) <= _MAX_IMAGE_BYTES else None
    if allow_https and urlparse(target).scheme.lower() == "https":
        try:
            with create_safe_httpx_client(timeout=10.0) as client:
                resp = client.get(target)
                resp.raise_for_status()
                return read_bounded_response(resp, _MAX_IMAGE_BYTES)
        except Exception:
            return None
    return None


class Command(BaseCommand):
    help = "Build or refresh the tenant-safe VisualReferenceEmbedding index."

    def add_arguments(self, parser) -> None:
        parser.add_argument(
            "--manifest",
            type=str,
            default="",
            help="Path to JSON manifest listing reference items with image_path.",
        )
        parser.add_argument(
            "--model-version",
            type=str,
            default="",
            help="Override model_version label (defaults to VISUAL_EMBEDDING_MODEL_VERSION).",
        )
        parser.add_argument(
            "--include-public-certs",
            action="store_true",
            help="Opt-in: also embed official_images from PublicCertIdentity.",
        )

    def _upsert_entry(self, entry: dict[str, Any], *, model_version: str, allow_https: bool) -> bool:
        ref_key = str(entry.get("reference_key") or "").strip()
        title = str(entry.get("title") or "").strip()
        image_path = str(entry.get("image_path") or "").strip()
        if not ref_key or not title or not image_path:
            return False
        img_bytes = _load_image_bytes(image_path, allow_https=allow_https)
        if not img_bytes:
            return False
        vec = compute_image_embedding(img_bytes)
        if not vec:
            return False
        blob = pack_embedding(vec)
        if not blob:
            return False
        side = str(entry.get("side") or VisualReferenceEmbedding.Side.OBVERSE).upper()
        if side not in VisualReferenceEmbedding.Side.values:
            side = VisualReferenceEmbedding.Side.OBVERSE
        VisualReferenceEmbedding.objects.update_or_create(
            reference_key=ref_key[:128],
            side=side,
            model_version=model_version[:64],
            defaults={
                "category": str(entry.get("category") or "COIN").upper()[:24],
                "series": str(entry.get("series") or "")[:120],
                "title": title[:200],
                "embedding_dim": len(vec),
                "embedding_blob": blob,
            },
        )
        return True

    def handle(self, *args: Any, **options: Any) -> None:
        manifest_path = str(options.get("manifest") or "").strip()
        model_version = (
            str(options.get("model_version") or "").strip()
            or str(getattr(settings, "VISUAL_EMBEDDING_MODEL_VERSION", "siglip-base-v1"))
        )
        include_certs = bool(options.get("include_public_certs"))

        entries: list[dict[str, Any]] = []
        if manifest_path:
            if not os.path.isfile(manifest_path):
                raise CommandError(f"Manifest file not found: {manifest_path}")
            with open(manifest_path, encoding="utf-8") as fh:
                loaded = json.load(fh)
            if not isinstance(loaded, list):
                raise CommandError("Manifest JSON must be a list of entry objects.")
            entries.extend(item for item in loaded if isinstance(item, dict))

        if include_certs:
            for cert in PublicCertIdentity.objects.exclude(official_images=[]):
                ref_key = f"cert:{cert.grading_service}:{cert.cert_number}".lower()
                title = cert.title or f"{cert.year} {cert.series} {cert.denomination}".strip()
                for idx, url in enumerate(cert.official_images[:2]):
                    if not isinstance(url, str):
                        continue
                    side = (
                        VisualReferenceEmbedding.Side.OBVERSE
                        if idx == 0
                        else VisualReferenceEmbedding.Side.REVERSE
                    )
                    entries.append(
                        {
                            "reference_key": ref_key,
                            "title": title or ref_key,
                            "series": cert.series,
                            "category": "SLAB",
                            "side": side,
                            "image_path": url,
                        }
                    )

        indexed = 0
        skipped = 0
        for entry in entries:
            if self._upsert_entry(entry, model_version=model_version, allow_https=include_certs):
                indexed += 1
            else:
                skipped += 1

        clear_embedding_index_cache()
        self.stdout.write(f"Indexed {indexed} visual embeddings (skipped {skipped}).")
