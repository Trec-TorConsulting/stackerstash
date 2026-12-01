# Design: Harden Vision, Images, and AI Identification Pipeline

## Context

`backend/apps/vision/` and `backend/apps/catalog/image_processing.py` form the intake and AI identification hot path. Audit Pod 3 (`pod3_backend_vision_images.md`) identified systemic gaps across SSRF, secret logging, decompression bombs, EXIF/GPS privacy, prompt injection, LLM output validation, cache isolation, CPU DoS, and worker deadline budgeting.

## Key Architectural Decisions

### 1. Centralized `safe_open_image()` & Unified Decoder Hardening
- **Location:** New `backend/apps/catalog/image_io.py` (extracted from monolithic `image_processing.py` alongside `VisionConfig.ready()` startup initialization).
- **Configuration:**
  - `Image.MAX_IMAGE_PIXELS = 25_000_000` (caps RGBA buffer at <= 100 MB) and `warnings.simplefilter("error", Image.DecompressionBombWarning)`.
  - `pillow_heif.options`: `AUX_IMAGES = False`, `DEPTH_IMAGES = False`, `THUMBNAILS = False`, `DECODE_THREADS = 1`, `DISABLE_SECURITY_LIMITS = False`.
- **Pre-Decode Validation:** Open with `Image.open(io.BytesIO(raw_bytes), formats=["JPEG", "PNG", "WEBP", "HEIF"])`, inspect `opened.width`, `opened.height`, `max_edge=8192`, and `max_aspect_ratio=12.0` *before* calling `ImageOps.exif_transpose()` or `.load()`. Use `opened.draft("RGB", ...)` for large JPEGs when downscaling.
- **Metadata Stripping:** Both `/vision/convert-image` and `_prepare_images_for_vision()` call `_strip_image_metadata()` unconditionally; any decode/enhance failure returns HTTP 400 (fail-closed, removing the raw-byte fallback in `services.py:249-250`).

### 2. IP-Pinned HTTP Transport for Ollama SSRF & Header Auth for Gemini
- **`validate_ollama_url` + `_post_ollama_chat`:** Reconstruct URL strictly from `(scheme, hostname, port)` with port allowlist (`80, 443, 11434` or `OLLAMA_ALLOWED_PORTS`), reject non-empty `path`/`query`/`fragment`, disable `localhost`/`127.0.0.1`/`.svc.cluster.local` in `OLLAMA_ALLOWED_HOSTS` when `DEBUG=False`, resolve all `getaddrinfo()` A/AAAA records, require `ip.is_global` (blocking RFC1918, loopback, link-local, CGNAT `100.64.0.0/10`, ULA/IPv6 IMDS), and dial via an IP-pinned `httpx.HTTPTransport` (`extensions={"sni_hostname": hostname}`) with `follow_redirects=False`, `trust_env=False`, and `MAX_OLLAMA_RESPONSE_BYTES = 2 * 1024 * 1024`.
- **Gemini Key Protection:** Replace `?key={api_key}` in `services.py:289-292` and `services.py:1453-1456` with `headers={"x-goog-api-key": api_key}`, set `httpx`/`httpcore` loggers to `WARNING` in `config/settings.py`, and add a global redaction `logging.Filter`.

### 3. Prompt Isolation, Cert Validation & Pydantic v2 Output Schemas
- Validate `barcode_hint` at `/vision/identify` ingress (`^[A-Za-z0-9._/-]{1,32}$`) and restrict `extract_barcode_hint()` (`ocr.py:102-105`) to matched cert numbers only.
- Use provider system-instruction roles (`systemInstruction` / `role: system`) and JSON-escaped `<untrusted_data>` blocks for `ocr_text[:2000]` and item fields.
- Validate `cert_number` (`^[A-Za-z0-9-]{4,24}$`) and `urllib.parse.quote(cert_number, safe="")` in `lookup_pcgs_cert()`.
- Parse LLM JSON via `JSONDecoder().raw_decode` (`isinstance(parsed, dict)`) into Pydantic v2 `CandidatePayload` and `AppraisalPayload` models enforcing finite numbers, `[0.0, 1.0]` bounds, `low_usd <= mid_usd <= high_usd`, and `http`/`https` schemes on `grounded_sources`.

### 4. Deadline Budgeting, Rate Limiting, CV Bounds & Cache Integrity
- **Rate Limits & Deadlines:** Apply `enforce_rate_limit` to `/vision/identify` (15 req/min) and `/vision/convert-image` (30 req/min). Start `deadline = time.monotonic() + 35.0` at the top of `identify_images()`, recompute `remaining` inside every model/retry loop, and persist `IdentificationJob` once at the return boundary.
- **CV Bounds:** Cap `detect_coin_in_slab` (`scale <= 1.0`, aspect `<= 3.5`), score only top-25 candidates on cropped float32 `dist_sq` in `detect_circular_coin`, replace `np.mgrid` with `np.ogrid` in `extract_rectangular_cutout`, and remove `detect_subject_crop_box` from `analyze_image_quality_and_forensics`.
- **Cache & Composites:** Require non-null `workspace` on `CertLookupCache` (`null=False` migration), add `expires_at` to both cache tables, store per-image dHash tuples + count (skipping fuzzy dHash for `PAPER`/`SLAB`), gate caching on `not gemini_quota_hit and ai_confidence >= 0.70`, and render 2x2 grids in `_build_vision_composite()`.
