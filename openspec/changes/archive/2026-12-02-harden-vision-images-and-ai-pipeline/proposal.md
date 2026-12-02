# Change: Harden Vision, Images, and AI Identification Pipeline

## Why

The adversarial audit of the image processing, Vision AI, OCR, and caching subsystem (`pod3_backend_vision_images.md`) identified 2 Critical and 9 High security, privacy, tenant-isolation, and availability risks:

1. **SSRF & Secret Leakage (`P3-SEC-01`, `P3-SEC-02`):** `validate_ollama_url` (`backend/apps/accounts/models.py:291-340`) lacks DNS resolution, IP pinning, CGNAT (`100.64.0.0/10`) checks, and path/port/fragment stripping, while `_post_ollama_chat` (`backend/apps/vision/services.py:460-489`) buffers unbounded responses and echoes socket errors. Meanwhile, `_call_gemini_vision_model` (`services.py:289-292`) and `estimate_item_value_with_ai` (`services.py:1453-1456`) embed decrypted BYOK Gemini API keys in `?key=` query strings logged at `INFO` by `httpx`.
2. **Decompression Bombs, Unvalidated Uploads & GPS EXIF Leakage (`P3-SEC-04`, `P3-SEC-05`, `P3-SEC-08`):** `PIL.Image.MAX_IMAGE_PIXELS` is left at the ~89.5M default (178.9M error threshold), `ImageOps.exif_transpose()` runs before dimension checks, `pillow_heif` decodes auxiliary/depth/thumbnail streams, and `Image.open()` has no format allowlist. `_infer_image_mime` (`services.py:197-200`) trusts client `Content-Type` before magic bytes, and `_prepare_images_for_vision` (`services.py:249-250`) fails open by sending raw unstripped bytes (including home GPS EXIF coordinates) to third-party AI APIs. `/vision/convert-image` (`backend/apps/vision/api.py:21-51`) leaks JPEG `comment` metadata and is vulnerable to `Content-Disposition` header injection.
3. **Prompt Injection, Unvalidated LLM Outputs & Tenant Cache Leakage (`P3-SEC-03`, `P3-SEC-06`, `P3-SEC-07`, `P3-SEC-09`):** Unsanitized `barcode_hint`, QR payloads, and `ocr_text` inject into LLM prompts and chain into PCGS API URL path traversal (`backend/apps/valuation/providers.py:89`). LLM JSON outputs lack Pydantic schema/range/URI validation. `identify_images()` calls `lookup_cert_cache()` without `workspace=workspace` (`services.py:866`), `ImageIdentificationCache` uses a single-image 9x8 dHash that collides across items and caches degraded Gemini-429 Ollama fallbacks without DB `expires_at` TTLs, and `_build_vision_composite` (`services.py:753`) drops photos 3 and 4.
4. **CPU/Worker DoS & Thread-Unsafe OCR (`P3-PERF-01`, `P3-REL-01`, `P3-REL-02`):** `/vision/identify` and `/vision/convert-image` have zero rate limiting; `detect_circular_coin` and `detect_coin_in_slab` (`backend/apps/catalog/image_processing.py:427-686`) expose synchronous CPU/upscale DoS; `identify_images` deadline math can exceed Gunicorn's 60s timeout and creates ghost `IdentificationJob` rows; `_get_ocr_engine` (`backend/apps/vision/ocr.py:12-32`) lacks thread-locking and permanently latches `_OCR_INIT_FAILED`.

## What Changes

- Centralize image decoding in `safe_open_image()` with `Image.MAX_IMAGE_PIXELS = 25_000_000`, `DecompressionBombWarning` as error, `formats=["JPEG", "PNG", "WEBP", "HEIF"]`, pre-decode header bounds, and hardened `pillow_heif.options`.
- Enforce magic-byte-first MIME validation, remove the fail-open raw-byte fallback in `_prepare_images_for_vision()`, strip EXIF/GPS/XMP/comment metadata in `/vision/convert-image`, and sanitize `Content-Disposition` filenames.
- Harden `validate_ollama_url` and `_post_ollama_chat` with IP-pinned `httpx` transport, `is_global` IP checks, port/path/fragment rejection, and 2 MiB response caps; move Gemini API keys to `x-goog-api-key` headers and mute/redact `httpx` logs.
- Delimit untrusted prompt inputs (`barcode_hint`, `ocr_text`, item fields), restrict QR extraction to matched cert numbers, validate/encode `cert_number` before PCGS calls, and validate all LLM JSON/URI outputs via Pydantic v2 schemas.
- Apply `enforce_rate_limit` to `/vision/identify` and `/vision/convert-image`, bound CV candidate loops and `detect_coin_in_slab` scaling, fix `identify_images()` deadline budgeting and single-write `IdentificationJob` persistence, and make RapidOCR initialization thread-safe with retry backoff.
- Enforce mandatory `workspace` on `CertLookupCache`, multi-image dHash matching, confidence/quota cache gates, `expires_at` TTLs, and 2x2 composite grids for 3-4 photo uploads.

## Impact

- **Affected Specs:** `vision-identification` (MODIFIED), `image-authenticity-and-quality-gate` (MODIFIED)
- **Affected Code:** `backend/apps/vision/{api.py,services.py,ocr.py,cache.py,models.py,apps.py,admin.py}`, `backend/apps/catalog/image_processing.py`, `backend/apps/accounts/models.py`, `backend/apps/valuation/providers.py`, `backend/config/settings.py`
- **Migrations:** Required for `CertLookupCache` (`workspace` non-nullable, `expires_at`), `ImageIdentificationCache` (`expires_at`, composite index), and `IdentificationJob` (composite index).
