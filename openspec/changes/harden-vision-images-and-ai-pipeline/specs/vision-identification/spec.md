# vision-identification Delta Specification

## MODIFIED Requirements

### Requirement: Camera and photo upload intake
The system SHALL allow users on mobile and desktop browsers to capture or upload raster image files (`JPEG`, `PNG`, `WEBP`, `HEIF`/`HEIC`) up to 10 MB per file (max 4 files) to initiate item identification, enforcing per-user/workspace and IP rate limits on `/vision/identify` and `/vision/convert-image`, validating uploaded payloads by magic bytes before client-declared `Content-Type`, stripping all EXIF/GPS/XMP/comment metadata before external AI transmission or JPEG conversion, sanitizing `Content-Disposition` filenames, and validating `OLLAMA_URL` with DNS resolution, `is_global` IP checks, and IP-pinned `httpx` transport.

#### Scenario: Reject non-image or spoofed MIME uploads before AI dispatch
- **WHEN** an authenticated editor uploads an SVG, HTML, PDF, or polyglot file (even with `Content-Type: image/jpeg`) to `/vision/identify`
- **THEN** magic-byte inspection and `safe_open_image()` reject the payload with HTTP 400 and never transmit raw bytes to any external AI provider

#### Scenario: Strip EXIF GPS and JPEG comments on all vision and conversion paths
- **WHEN** an image containing EXIF GPS coordinates or a JPEG `COM` comment is submitted to `/vision/identify` or `/vision/convert-image`
- **THEN** `_strip_image_metadata()` removes all EXIF, GPS, XMP, and comment segments before forwarding to AI providers or returning converted JPEG bytes, and preprocessing failures fail closed with HTTP 400 instead of sending raw bytes

#### Scenario: Enforce Vision endpoint rate limits and safe Content-Disposition headers
- **WHEN** a user exceeds the Vision rate limit or uploads a file named `../../evil";\r\n.heic` to `/vision/convert-image`
- **THEN** the endpoint returns HTTP 429 when throttled and sanitizes `Content-Disposition` to an ASCII-safe basename (`[A-Za-z0-9_-]{1,64}.jpg`) without leaking internal decoder exception details

#### Scenario: Capture obverse and reverse for identification
- **WHEN** a user captures or uploads one or more images in the intake flow and triggers identification
- **THEN** the system normalizes image orientation and dimensions, stores the images as draft item media, and returns structured candidate metadata for user review before saving

#### Scenario: Viewfinder-aligned high-resolution capture
- **WHEN** a user frames an item inside the guided camera viewfinder and captures a photo
- **THEN** the resulting image matches the visible zoomed viewfinder crop rather than uncropped outer sensor margins

#### Scenario: Upright EXIF orientation on mobile capture and upload
- **WHEN** a user captures or selects a portrait or rotated photo via native mobile camera or file picker
- **THEN** the system decodes and bakes EXIF orientation into upright pixel dimensions before previewing, identifying, and uploading the photo

#### Scenario: Dynamic bounding-box detection without preselecting item type
- **WHEN** a user opens the guided camera in default Auto-Detect mode and holds the camera over a coin, bullion bar, graded slab, paper banknote, or Goldback
- **THEN** the viewfinder detects the foreground subject's bounding box and shape class (`coin`, `slab`, or `note`) in real time and adapts the on-screen target reticle around the item without requiring the user to preselect a category

#### Scenario: Default CoinSnap-style auto-snap on locked perfect shot
- **WHEN** Auto-Capture is active (enabled by default) and the detected subject remains centered, properly sized, unclipped, sharp, properly exposed, glare-free, and steady across consecutive evaluation ticks
- **THEN** the viewfinder displays lock-on progress, automatically triggers high-resolution capture with visual shutter feedback, crops around the detected subject region, and initializes the interactive review step with the detected aspect preset (`coin`, `slab`, or `note`)

#### Scenario: Wait for reverse photo in camera Front-and-Back flow
- **WHEN** a user takes a Front (`OBVERSE`) photo using the camera intake button
- **THEN** the system stages and auto-crops the Front photo locally without immediately calling Vision AI, prompting for **Snap Back** and automatically running identification once the Back (`REVERSE`) photo is captured (unless the user explicitly clicks **Identify with AI** for a single-sided item)

#### Scenario: Gemini 429 quota exhaustion with Groq fallback
- **WHEN** Gemini vision returns an HTTP 429 quota exhaustion error and Groq is configured
- **THEN** the identification pipeline cascades to supported Groq vision models (`qwen/qwen3.8-27b`) and successfully identifies the collectible

#### Scenario: Local cluster Ollama intake
- **WHEN** a user or environment configures Ollama URL using an allowlisted cluster hostname (e.g. `http://ollama.ollama.svc.cluster.local:11434`)
- **THEN** URL validation accepts the allowlisted cluster service URL without triggering SSRF suffix rejections

### Requirement: Slab barcode, QR, and cert number extraction
The system SHALL extract certification numbers from slab barcodes/QR codes and validate `barcode_hint` form inputs against `^[A-Za-z0-9._/-]{1,32}$`, returning only matched certification numbers from `extract_barcode_hint()` rather than arbitrary QR text, and validating and URL-encoding `cert_number` (`^[A-Za-z0-9-]{4,24}$`) before querying `CertLookupCache` (scoped strictly to the active `workspace`) or external grading APIs.

#### Scenario: Arbitrary QR payload does not inject into prompts or PCGS URLs
- **WHEN** an uploaded image contains a QR code with non-cert text or path traversal characters (`../../other`)
- **THEN** `extract_barcode_hint()` returns an empty string, `barcode_hint` validation rejects invalid characters with HTTP 400/422, and PCGS API calls percent-encode `cert_number` after regex validation

#### Scenario: Workspace-isolated cert cache lookup during identification
- **WHEN** `identify_images()` checks `CertLookupCache` for an extracted grading service and cert number
- **THEN** `lookup_cert_cache()` requires a non-null `workspace` and queries only that workspace's non-expired (`expires_at > now`) cache entries

#### Scenario: Scan or extract PCGS/NGC cert number
- **WHEN** an image contains a readable slab barcode, QR code, or cert label
- **THEN** the system extracts the exact grading service and certification number and surfaces a verification link

#### Scenario: Bounded identification deadline and OCR fallback guard
- **WHEN** upstream vision providers fail or cascade near the request budget
- **THEN** `identify_images` enforces a `48.0s` total deadline (safely below Gunicorn's `60s` production worker timeout), preprocesses local `RapidOCR` inputs at `800px` max dimension, and skips `RapidOCR` when fewer than `10.0s` remain—returning a structured `MANUAL_FALLBACK` response instead of a worker-timeout `500`

### Requirement: Gemini quota resilience and payload optimization
The system SHALL authenticate Gemini requests using the `x-goog-api-key` HTTP header (never `?key=` URL query parameters), configure `httpx`/`httpcore` loggers at `WARNING` with log-record secret redaction, include all 1 to 4 uploaded photos in `_build_vision_composite()` (using a 2x2 grid for 3-4 images), and bypass `ImageIdentificationCache` persistence whenever `gemini_quota_hit` is true or `ai_confidence < 0.70`.

#### Scenario: Gemini API key is never logged in HTTP URLs
- **WHEN** the backend calls Gemini Vision or AI Appraisal
- **THEN** the key is sent in the `x-goog-api-key` header and no plaintext API key appears in application logs or sanitized error messages

#### Scenario: All four uploaded photos reach cloud Vision providers
- **WHEN** a user uploads 3 or 4 photos (obverse, reverse, slab label, CoA) to `/vision/identify`
- **THEN** `_build_vision_composite()` arranges all uploaded images into a 2x2 composite grid rather than dropping images 3 and 4

#### Scenario: Appraisal photos are downscaled before sending to AI
- **WHEN** the system prepares stored item photos for multimodal AI appraisal
- **THEN** it normalizes orientation and downscales oversized images before encoding rather than transmitting raw full-resolution files

#### Scenario: Short-circuit ungrounded appraisal retry on HTTP 429
- **WHEN** a grounded Gemini AI appraisal request fails with HTTP 429
- **THEN** the system does not immediately issue a second ungrounded Gemini call to the same exhausted model and instead advances to the next fallback model or provider

### Requirement: Vision identification respects request time budget and avoids Gunicorn worker timeout
The system SHALL initialize a single monotonic request deadline (`<= 35s`) at the start of `identify_images()`, pass it into OCR/QR extraction, recompute remaining budget before every provider model and retry call (aborting if `< 3.0s` remains), persist `IdentificationJob` and run `_run_image_verification()` exactly once at the single return boundary, and reuse precomputed OCR/hints on fallback.

#### Scenario: Recompute deadline across multi-model loops without ghost jobs
- **WHEN** Gemini, Groq, or OpenRouter models time out during `identify_images()` or `estimate_item_value_with_ai()`
- **THEN** remaining budget is recomputed before each attempt, no negative timeout is passed to `httpx.Client`, and at most one `IdentificationJob` row is persisted for the request

#### Scenario: Provider cascade falls back to local OCR within worker timeout
- **WHEN** cloud vision providers and Ollama fail or time out during an identification request
- **THEN** local OCR preprocessing and extraction complete within the Gunicorn worker timeout without `SIGKILL`

## ADDED Requirements

### Requirement: Prompt injection isolation and strict LLM JSON validation
The system SHALL separate system instructions from untrusted `ocr_text` (capped at 2,000 chars), `barcode_hint`, and item metadata using provider system-instruction roles and `<untrusted_data>` delimiters, and validate all normalized LLM identification and appraisal outputs through Pydantic v2 schemas enforcing enum allowlists, finite numeric ranges, `low_usd <= mid_usd <= high_usd`, and `http`/`https` URI schemes on `grounded_sources`.

#### Scenario: Reject or clamp malformed LLM outputs and unsafe URIs
- **WHEN** an LLM returns `NaN` confidence, inverted valuation bands, an unknown enum, or a `javascript:` URI in grounded sources
- **THEN** Pydantic normalization clamps/defaults invalid fields safely and strips non-`http`/`https` URIs before caching or returning the response

### Requirement: Thread-safe RapidOCR initialization and bounded execution
The system SHALL guard RapidOCR engine initialization with a `threading.Lock()`, replace permanent `_OCR_INIT_FAILED` latching with a 60-second monotonic retry-after backoff, enforce per-image deadline checks and output line/character caps, and safely parse malformed RapidOCR confidence tuples.

#### Scenario: Concurrent cold-start OCR requests initialize one engine
- **WHEN** multiple worker threads invoke `extract_text_from_images()` concurrently on cold start
- **THEN** only one ONNX Runtime instance is initialized under the lock, and transient initialization failures retry after 60 seconds

### Requirement: Multi-image perceptual cache integrity and TTL expiration
The system SHALL match `ImageIdentificationCache` fuzzy dHash hits only when image count and all per-image hashes match (skipping fuzzy dHash for `PAPER`, `SLAB`, or conflicting OCR cert/serial/year tokens), enforce `expires_at` TTLs on both `ImageIdentificationCache` and `CertLookupCache`, and update `hit_count` atomically with `F("hit_count") + 1`.

#### Scenario: Distinct notes or slabs on the same desk do not collide
- **WHEN** two different banknotes or graded slabs are photographed on the same background surface
- **THEN** fuzzy 9x8 dHash matching is skipped so the second item never inherits the first item's serial number, cert number, or valuation
