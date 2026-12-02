# Tasks: Harden Vision, Images, and AI Identification Pipeline

## 1. Image Decoder Hardening & Metadata Privacy
- [x] 1.1 Create centralized `safe_open_image()` in `backend/apps/catalog/image_io.py` (and initialize `Image.MAX_IMAGE_PIXELS = 25_000_000`, `DecompressionBombWarning` as error, and `pillow_heif.options` in `VisionConfig.ready()`).
- [x] 1.2 Enforce `formats=["JPEG", "PNG", "WEBP", "HEIF"]`, pre-decode width/height/aspect-ratio checks, JPEG `draft()`, `LA`/`P` alpha preservation, and `max_dimension` cap in `rotate_item_image()`.
- [x] 1.3 Rewrite `_infer_image_mime()` to inspect magic bytes first with strict MIME allowlist, remove the fail-open raw-byte fallback in `_prepare_images_for_vision()`, and call `_strip_image_metadata()` in `/vision/convert-image`.
- [x] 1.4 Sanitize `Content-Disposition` filenames (`[A-Za-z0-9_-]{1,64}.jpg`) and return generic HTTP 400 messages in `/vision/convert-image`.

## 2. SSRF, Secret Logging & Prompt/Output Security
- [x] 2.1 Harden `validate_ollama_url()` and `_post_ollama_chat()` with port/path/fragment rejection, `DEBUG=False` allowlist tightening, `getaddrinfo()` + `ip.is_global` checks, IP-pinned `httpx.HTTPTransport`, `MAX_OLLAMA_RESPONSE_BYTES`, and opaque error messages.
- [x] 2.2 Move Gemini BYOK keys from `?key=` query strings to `x-goog-api-key` headers, set `httpx`/`httpcore` loggers to `WARNING`, and add a global log redaction filter in `backend/config/settings.py`.
- [x] 2.3 Validate `barcode_hint` (`^[A-Za-z0-9._/-]{1,32}$`), restrict `extract_barcode_hint()` to matched cert numbers, separate system/user prompt roles with `<untrusted_data>` delimiters, and validate/URL-encode `cert_number` before PCGS calls.
- [x] 2.4 Validate all LLM identification and appraisal JSON payloads (and `http`/`https` `grounded_sources` URIs) using Pydantic v2 schemas, and define `IdentifyOut` + `Literal` form types on `/vision/identify`.

## 3. Rate Limiting, CV DoS Prevention, Deadlines & RapidOCR
- [x] 3.1 Apply `enforce_rate_limit` to `/vision/identify` and `/vision/convert-image`.
- [x] 3.2 Optimize `detect_coin_in_slab()`, `detect_circular_coin()`, `extract_rectangular_cutout()`, and `analyze_image_quality_and_forensics()` to eliminate upscaling, full-grid `np.sqrt`, `np.mgrid`, and hot-path `detect_subject_crop_box()`.
- [x] 3.3 Start `deadline` at the top of `identify_images()`, recompute remaining budget inside every model/retry loop, and refactor `_attempt_ocr_fallback()` so `IdentificationJob` and `_run_image_verification()` run once at the return boundary.
- [x] 3.4 Add `threading.Lock()`, 60-second retry backoff, deadline checks, line/char caps, and safe confidence parsing to `backend/apps/vision/ocr.py`.

## 4. Cache Isolation, Composites & Verification
- [x] 4.1 Add migration making `CertLookupCache.workspace` non-nullable, adding `expires_at` to `CertLookupCache` and `ImageIdentificationCache`, and adding composite workspace/timestamp indexes.
- [x] 4.2 Update `cache.py` and `services.py` for mandatory `workspace`, per-image dHash tuples, `PAPER`/`SLAB` fuzzy-dHash bypass, `not gemini_quota_hit and ai_confidence >= 0.70` gating, atomic `F("hit_count") + 1`, and 2x2 grids in `_build_vision_composite()`.
- [x] 4.3 Add regression tests for decompression bombs, EXIF/GPS & JPEG comment stripping, DNS-rebinding/CGNAT SSRF, `x-goog-api-key` log safety, prompt injection, LLM schema validation, dHash non-collision, and RapidOCR concurrency.
