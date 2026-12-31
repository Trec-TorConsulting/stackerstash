# vision-identification Specification

## Purpose
Provides mobile-first camera capture and photo upload workflows that identify coins, paper currency, bullion bars, rounds, and graded slabs using Vision AI and barcode/QR/OCR cert extraction.

## Requirements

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

### Requirement: Multimodal Vision AI identification with fallback
The system SHALL identify items using a local-first cascade—checking image hash caches, decoding barcodes/QR codes, running local OCR, matching the static reference catalog, and, when that pass yields a valid grading service and cert number, performing a live grading-service lookup—before invoking a text-only LLM tier on rich OCR text or escalating to Vision AI when local, cert, and text tiers cannot **confidently and grounded** resolve the item. When `OCR_TEXT` or Vision AI extracts a valid grading service and cert number not yet verified, the pipeline SHALL run post-extraction authority confirmation within the remaining request budget. A text-only LLM result SHALL NOT finalize identification when its title, denomination, metal, purity, or weight claims are not supported by the OCR text or a static/catalog match.

#### Scenario: Identify a Geiger silver bar or paper bill via Vision AI
- **WHEN** a user submits a photo of a Geiger silver slab or US/foreign paper banknote that requires Vision AI escalation
- **THEN** the system returns structured JSON fields (category, metal/weight or denomination/series, refiner/issuer, confidence score, and any unverified condition estimate clearly separated from certified grades) pre-filled into the item form

#### Scenario: Cascade across Gemini models on HTTP 429 quota error
- **WHEN** the primary Gemini model returns HTTP 429 or a quota-exhausted error
- **THEN** the system automatically retries the request against the next configured Gemini model in the cascade before falling back to secondary providers

#### Scenario: Resolve item locally via barcode, OCR, and static catalog without AI
- **WHEN** submitted photo(s) contain readable slab text, Goldback markings, or bullion inscriptions that match the static reference catalog
- **THEN** the system returns structured candidate metadata in under one second using zero AI tokens and labels the provider as local/OCR

#### Scenario: Text-only LLM tier when OCR extracts text without a static match
- **WHEN** local OCR extracts substantial text from the image(s) that does not match a static catalog entry **and** the text contains grounded identifying fields for the claimed type (e.g. denomination and/or metal for coins, cert+service for slabs, set/card number for cards)
- **THEN** the system may send only the extracted OCR text (without images) to the configured LLM (Gemini, OpenAI, Anthropic Claude, Groq, OpenRouter, or Ollama) before considering Vision AI

#### Scenario: Under-specified OCR mottos escalate to Vision AI
- **WHEN** OCR yields generic circulating mottos and a year (e.g. `LIBERTY`, `UNITED STATES`, `E PLURIBUS UNUM`, `2019`) without a grounded denomination/metal match, and no static catalog hit exists
- **THEN** the system MUST NOT finalize an `OCR_TEXT` bullion/medal candidate; it escalates to compact Vision AI (Gemini → OpenAI → Anthropic Claude → Groq → OpenRouter → Ollama) using the photo(s)

#### Scenario: Compact Vision AI escalation with fallback
- **WHEN** local, OCR, cert, and text-only tiers cannot confidently identify the item
- **THEN** the system sends a compact composite image to the first configured Vision AI provider in the cascade (Gemini → OpenAI → Anthropic Claude → Groq → OpenRouter → Ollama) and returns structured JSON fields or a `MANUAL_FALLBACK` response if all providers fail

#### Scenario: Identify item using BYOK OpenAI Vision
- **WHEN** Gemini is not configured (or fails/is in cooldown) and the workspace has an `OPENAI_API_KEY` configured
- **THEN** the system sends the compact composite image to OpenAI's multimodal chat completions endpoint, returns structured candidate metadata, and labels `provider_used` as `OPENAI`

#### Scenario: Identify item using BYOK Anthropic Claude Vision
- **WHEN** Gemini and OpenAI are not configured (or fail/are in cooldown) and the workspace has an `ANTHROPIC_API_KEY` configured
- **THEN** the system sends the compact composite image to Anthropic's Messages API with base64 image blocks, returns structured candidate metadata, and labels `provider_used` as `CLAUDE`

#### Scenario: Fallback to Ollama when Gemini fails
- **WHEN** configured cloud AI providers (such as Gemini, OpenAI, or Anthropic Claude) return a rate-limit or network error and the workspace has an Ollama URL configured
- **THEN** the system retries identification against the Ollama vision model and labels the provider used

#### Scenario: Graceful manual entry when no AI provider is configured
- **WHEN** no AI provider is configured or all configured providers fail
- **THEN** the system preserves the uploaded photos and lets the user complete and save the item manually without data loss

### Requirement: Slab barcode, QR, and cert number extraction
The system SHALL extract certification numbers from slab barcodes/QR codes and validate `barcode_hint` form inputs against `^[A-Za-z0-9._/-]{1,32}$`, returning only matched certification numbers from `extract_barcode_hint()` rather than arbitrary QR text, and validating and URL-encoding `cert_number` (`^[A-Za-z0-9-]{4,24}$`) before querying cert identity and the workspace price cache or external grading APIs, returning normalized `cert_verification_status`, `cert_verification_source`, and `cert_verification_url` metadata on slab candidates.

#### Scenario: Arbitrary QR payload does not inject into prompts or PCGS URLs
- **WHEN** an uploaded image contains a QR code with non-cert text or path traversal characters (`../../other`)
- **THEN** `extract_barcode_hint()` returns an empty string, `barcode_hint` validation rejects invalid characters with HTTP 400/422, and PCGS API calls percent-encode `cert_number` after regex validation

#### Scenario: Workspace-isolated cert cache lookup during identification
- **WHEN** `identify_images()` checks the cert cache for an extracted grading service and cert number
- **THEN** price and raw provider fields come only from that workspace's non-expired cache, and identity fields may come from the shared public cert cache

#### Scenario: Scan or extract PCGS/NGC cert number
- **WHEN** an image contains a readable slab barcode, QR code, or cert label
- **THEN** the system extracts the exact grading service and certification number and surfaces a verification link and verification status

#### Scenario: Bounded identification deadline and OCR fallback guard
- **WHEN** upstream vision providers fail or cascade near the request budget
- **THEN** `identify_images` enforces a `35.0s` total deadline (safely below Gunicorn's `60s` production worker timeout), preprocesses local `RapidOCR` inputs at `800px` max dimension, and skips `RapidOCR` when fewer than `10.0s` remain—returning a structured `MANUAL_FALLBACK` response instead of a worker-timeout `500`

#### Scenario: Shared identity does not include another vault's price
- **WHEN** identification uses a shared cert identity hit and this workspace has no price cache for that cert
- **THEN** the candidate includes grade and identity facts and does not include a market value from another workspace

### Requirement: Hands-free auto-capture on steady, well-framed shots
The system SHALL provide an optional hands-free Auto-Capture mode in the guided camera viewfinder that automatically captures a photo once consecutive live frames are well-lit, sharp, and physically steady, with clear countdown feedback and a flip delay between obverse and reverse steps.

#### Scenario: Auto-capture fires after consecutive steady good frames
- **WHEN** Auto-Capture is enabled and the live viewfinder detects consecutive well-lit, sharp, and stable frames meeting the lock-on threshold
- **THEN** the system displays a clear hold-steady indicator and automatically captures the current frame without requiring a manual shutter tap

#### Scenario: Cooldown before arming reverse auto-capture
- **WHEN** the front (obverse) photo is captured and the modal advances to Step 2 (Back / Reverse)
- **THEN** Auto-Capture pauses briefly so the user has time to flip the item before evaluating frames for the second shot

#### Scenario: Native reverse starts at 1x and snaps on green
- **WHEN** native Scan Capture advances from the front photo to the back with Auto-Snap on
- **THEN** zoom resets to 1x for the back, and once the guide is green the still is taken without a locking autofocus wait or a long same-side compare

#### Scenario: User can toggle Auto-Capture off for manual shutter
- **WHEN** the user disables Auto-Capture in the camera controls
- **THEN** the system never fires the shutter automatically and waits for the user's manual capture tap

### Requirement: Smart auto-zoom framing with manual override
The system SHALL provide an optional Auto-Zoom mode that detects when a centered item is too small inside the reticle and smoothly zooms in (via hardware camera zoom when supported or reticle-centered digital crop otherwise), while allowing immediate manual zoom override.

#### Scenario: Auto-zoom steps in when subject is small in the reticle
- **WHEN** Auto-Zoom is enabled and live frame analysis indicates the subject's detail is concentrated in a small inner region relative to the full reticle
- **THEN** the system smoothly increases zoom within a safe upper bound so the item fills more of the captured frame

#### Scenario: Manual zoom slider overrides auto-zoom
- **WHEN** the user adjusts the zoom slider manually while Auto-Zoom is active
- **THEN** the system yields to the user's chosen zoom level and disables Auto-Zoom for the current side so it does not fight manual adjustment

#### Scenario: Native manual zoom does not carry onto the back
- **WHEN** the user pins 2x or 3x on the front and the native app advances to the back
- **THEN** the back opens at 1x and auto-zoom is allowed to run again for that side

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

### Requirement: Local OCR and text-only catalog fallback
The system SHALL run local in-process OCR when multimodal vision providers are unavailable or fail, extract structured numismatic/currency hints, and perform a text-only LLM parse or deterministic catalog/cert/melt lookup so readable items return populated metadata instead of an empty form. Text-only results SHALL remain consistent with OCR evidence: the system SHALL NOT invent precious-metal bullion or medal identities from motto-only OCR that equally fits circulating coinage.

#### Scenario: Extract slab or banknote text via local OCR and text-only lookup
- **WHEN** all multimodal vision providers fail or are unconfigured and the uploaded image contains readable slab, banknote, or coin text
- **THEN** the system extracts text locally via OCR, parses structured hints (year, denomination, grading service, cert number, serial number, metal/purity), structures them via text-only AI and enriches catalog facts via PCGS/Numista/catalog lookup, and returns a populated candidate labeled with the fallback provider

#### Scenario: Send OCR text without images to text-only fallback
- **WHEN** local OCR extracts text and a lightweight text-only AI provider (such as Gemini Flash-Lite text, Groq, OpenRouter, or Ollama) is available
- **THEN** the system sends only the extracted text prompt with no image payload to structure the candidate metadata

#### Scenario: Reject motto-only silver medal hallucination
- **WHEN** OCR text from a Lincoln cent (or similar circulating US coin) contains year and mottos such as `LIBERTY` / `E PLURIBUS UNUM` / `UNITED STATES` but denomination cues like `ONE CENT` are missing or ignored by the text-only model, which returns a silver medal/bullion title
- **THEN** the system discards or refuses to accept that candidate as final `OCR_TEXT`, does not cache it as an image identification hit, and continues the cascade (Vision AI when available, otherwise a low-confidence / manual-friendly candidate without fabricated fine troy ounces)

### Requirement: OCR_TEXT candidate grounding before accept and cache
Before returning `provider_used=OCR_TEXT` as a successful final identification—and before storing that candidate in the image identification cache—the system SHALL verify that critical claims are grounded in OCR text or deterministic catalog/cert data. Ungrounded candidates SHALL escalate to Vision AI when providers remain available within the identify deadline.

#### Scenario: Grounded slab OCR_TEXT may short-circuit
- **WHEN** OCR includes a grading service and cert number (or other strong slab identifiers) and the text-only candidate preserves those fields
- **THEN** the system may accept and cache the `OCR_TEXT` result without Vision escalation

#### Scenario: Grounded ONE CENT OCR prefers circulating cent identity
- **WHEN** OCR text includes `ONE CENT` or equivalent cent denomination cues with a readable year
- **THEN** the system MUST NOT accept a silver/gold medal or multi-ounce bullion `OCR_TEXT` title; it resolves toward a US cent / Lincoln cent candidate via catalog or Vision rather than a precious-metal medal

#### Scenario: Ungrounded OCR_TEXT is not cached
- **WHEN** a text-only LLM returns a titled candidate that fails grounding checks
- **THEN** the system does not write that candidate into `ImageIdentificationCache` for the uploaded image hash

### Requirement: Hardware still capture with continuous autofocus
When the browser supports the MediaStream Image Capture capability, the guided camera SHALL request continuous autofocus on the active video track (when supported by hardware capabilities) and trigger a full-resolution hardware still capture (`takePhoto`) on shutter press rather than grabbing a lower-resolution video preview frame.

#### Scenario: Hardware still capture on supported browsers
- **WHEN** a user taps Capture in the guided camera on a browser supporting `ImageCapture.takePhoto()`
- **THEN** the system captures a full-resolution still photo from the camera sensor, applies any active zoom crop and max-dimension normalization, and advances to the next step or completes capture

#### Scenario: Continuous autofocus requested when supported
- **WHEN** the guided camera opens a video stream whose track capabilities include continuous `focusMode`
- **THEN** the system applies continuous autofocus constraints to the video track without throwing on devices that omit focus controls

### Requirement: Instant burst best-frame fallback
When hardware `ImageCapture.takePhoto()` is unavailable or fails (such as on iOS Safari), the guided camera SHALL capture a rapid short burst of frames on shutter press and automatically select the sharpest frame based on edge contrast, rather than requiring the user to hold still before tapping Capture.

#### Scenario: Burst best-frame selection on fallback browsers
- **WHEN** a user taps Capture on a browser without `ImageCapture.takePhoto()` support
- **THEN** the system samples a short burst of consecutive video frames, scores each frame's sharpness, and outputs the sharpest frame as the captured image

### Requirement: Non-blocking advisory framing feedback and dual-step native capture
The guided camera's live quality indicator SHALL provide non-blocking advisory feedback (lighting, glare, and framing) without preventing or delaying shutter capture, and the native device camera trigger SHALL remain available for both front (obverse) and back (reverse) capture steps.

#### Scenario: Capture enabled regardless of stability state
- **WHEN** the camera stream is ready while the user's hand is slightly moving
- **THEN** the Capture button remains enabled and responsive without forcing the user to wait for a stability lock

#### Scenario: Native camera capture available on back step
- **WHEN** the user completes the front photo and advances to the back (reverse) step
- **THEN** the user can trigger the device's native camera input for the back photo in addition to the live viewfinder shutter

### Requirement: Real-time capture quality, glare, and auto-capture guidance
The system SHALL evaluate live viewfinder frames within the target guide area for sharpness, exposure, stability, and specular glare, and SHALL provide an optional Auto-Capture mode that triggers capture when all quality gates are satisfied.

#### Scenario: Specular glare warning on reflective coins or slabs
- **WHEN** live viewfinder analysis detects concentrated saturated highlights over the framed subject
- **THEN** the system displays a glare warning advising the user to tilt the item or diffuse lighting and pauses auto-capture until glare clears

#### Scenario: Auto-capture when steady and sharp
- **WHEN** Auto-Capture is enabled and the framed subject remains sharp, properly exposed, glare-free, and steady for consecutive evaluation frames
- **THEN** the system automatically captures the photo without requiring a manual shutter tap

### Requirement: Interactive Front and Back crop and rotate review
The system SHALL present an interactive crop, zoom, and 90-degree rotation review step for each captured Front (Obverse) and Back (Reverse) image before confirming, and SHALL allow re-cropping, rotating, or retaking any draft photo prior to saving.

#### Scenario: Review and adjust Front photo before capturing Back
- **WHEN** the user captures the Front (Obverse) photo in guided camera mode
- **THEN** the system displays an interactive review view allowing the user to pan, pinch/zoom to the subject, rotate in 90-degree increments, or retake before advancing to the Back (Reverse) step

#### Scenario: Re-crop or rotate draft photos on the scan page
- **WHEN** a user reviews draft Obverse or Reverse thumbnails on the scan intake page
- **THEN** the user can open the interactive crop and rotate editor on any draft photo before saving the item

### Requirement: Goldback denomination, weight, and taxonomy normalization
The system SHALL recognize Goldback Aurum 24K gold foil currency notes across all official denominations (`1/4`, `1/2`, `1`, `2`, `3`, `5`, `10`, `25`, `50`, `100`) and US state/local series, and SHALL deterministically normalize their category (`PAPER`), country (`United States`), metal (`GOLD`), purity (`0.9999`), weight unit (`OZ_T`), and exact troy-ounce gold weight (`denomination / 1000`).

#### Scenario: Identify a fractional or multi-unit Goldback note
- **WHEN** Vision AI or OCR identifies a Goldback note of denomination `1/4`, `1/2`, `1`, `2`, `5`, `10`, `25`, `50`, or `100`
- **THEN** the candidate normalizer sets `category` to `PAPER`, `country` to `United States`, `metal_type` to `GOLD`, `purity` to `0.9999`, `weight_unit` to `OZ_T`, and `weight_value` to `denomination / 1000` (e.g., `0.00025` for `1/4 Goldback` and `0.002` for `2 Goldback`), never confusing fractional Goldbacks with `1/4 oz` or `1/2 oz` bullion

### Requirement: Gemini vision model cascade avoids retired models
`GEMINI_VISION_MODELS` SHALL only include active Gemini vision models (`gemini-2.5-flash` and `gemini-2.5-flash-lite`) and SHALL NOT attempt retired models such as `gemini-2.0-flash`.

#### Scenario: Gemini rate limit falls back without 404 wasted call
- **WHEN** `gemini-2.5-flash` and `gemini-2.5-flash-lite` return 429 rate-limit responses
- **THEN** the Gemini cascade stops without issuing a request to `gemini-2.0-flash` and proceeds to the next provider in the fallback chain

### Requirement: Ollama vision parsing handles empty, NDJSON, and non-JSON payloads within bounded timeout
`_call_ollama_vision` SHALL enforce a bounded timeout (default `25.0` seconds) and parse either standard JSON responses or newline-delimited JSON (NDJSON) chunks, raising a descriptive `ValueError` when the body or extracted message content is empty or unparseable.

#### Scenario: Ollama returns NDJSON chunks
- **WHEN** Ollama responds with multiple newline-delimited JSON objects containing `message.content`
- **THEN** `_call_ollama_vision` concatenates the content chunks and extracts the JSON identification object

#### Scenario: Ollama returns empty body or non-JSON text
- **WHEN** Ollama responds with HTTP 200 and an empty body or unparseable text
- **THEN** `_call_ollama_vision` raises a descriptive `ValueError` without crashing the fallback chain

### Requirement: Vision identification respects request time budget and avoids Gunicorn worker timeout
The system SHALL initialize a single monotonic request deadline (`<= 35s`) at the start of `identify_images()`, pass it into OCR/QR extraction, recompute remaining budget before every provider model and retry call (aborting if `< 3.0s` remains), persist `IdentificationJob` and run `_run_image_verification()` exactly once at the single return boundary, and reuse precomputed OCR/hints on fallback.

#### Scenario: Recompute deadline across multi-model loops without ghost jobs
- **WHEN** Gemini, Groq, or OpenRouter models time out during `identify_images()` or `estimate_item_value_with_ai()`
- **THEN** remaining budget is recomputed before each attempt, no negative timeout is passed to `httpx.Client`, and at most one `IdentificationJob` row is persisted for the request

#### Scenario: Provider cascade falls back to local OCR within worker timeout
- **WHEN** cloud vision providers and Ollama fail or time out during an identification request
- **THEN** local OCR preprocessing and extraction complete within the Gunicorn worker timeout without `SIGKILL`

### Requirement: Ollama vision and appraisal fallback avoids grammar-lock empty responses
`_call_ollama_vision` and `estimate_item_value_with_ai` SHALL NOT force `"format": "json"` on Ollama `/api/chat` requests, SHALL use a `45.0` second timeout (bounded by the request deadline), and SHALL fall back to `message.thinking` if `message.content` and `response` are empty.

#### Scenario: Gemini 429 triggers Ollama basic identification
- **WHEN** Gemini returns `429 Too Many Requests` during `identify_images` and an Ollama URL is configured
- **THEN** `_call_ollama_vision` completes without `"format": "json"`, parses the JSON block from Ollama's response, and returns `quota_deferred: true` alongside the identified candidate

### Requirement: Deferred AI batch queue updates items when Gemini quota returns
`CollectionItem` SHALL track `ai_enrichment_pending`, `ai_enrichment_attempts`, `ai_enrichment_last_error`, and `ai_enqueued_at`. Items identified or appraised during a Gemini 429 fallback SHALL be marked `ai_enrichment_pending = True`, and a periodic Celery Beat task (`apps.valuation.tasks.process_deferred_ai_enrichment_task`) SHALL batch-process pending items when Gemini quota is available, stopping the batch early if Gemini still returns 429.

#### Scenario: Batch worker processes pending items and stops on 429
- **WHEN** `process_deferred_ai_enrichment_task` runs with pending items
- **THEN** it enriches and appraises items using Gemini and clears `ai_enrichment_pending`, or increments `ai_enrichment_attempts` and stops the current batch if Gemini returns 429

### Requirement: Fast basic bulk add mode
The system SHALL provide a Fast Bulk Mode for batch intake that identifies items using local auto-crop, barcode/QR decoding, OCR, and static reference catalog matching only, uploads photos in parallel, computes immediate spot-melt valuation, and skips or defers full AI appraisal.

#### Scenario: Fast bulk catalog of paired photos
- **WHEN** a user enables Fast Bulk Mode on a batch of Front/Back photo pairs and starts cataloging
- **THEN** the system identifies each pair via the local-only pipeline (zero Vision AI calls), creates each item with `auto_appraise=false`, uploads both photos in parallel, and applies live spot-melt valuation immediately

### Requirement: Trading and collectible card identification
The system SHALL identify trading cards, Pokémon cards, TCG cards, and sports cards via local OCR, reference catalog matching, and Vision AI, extracting `category="CARD"`, `card_game`, `set_name`, `set_code`, `card_number`, `rarity`, `card_finish`, `card_edition`, `language`, `year`, and `metal_type="NONE"`.

#### Scenario: Identifying a raw Pokémon card
- **WHEN** a user captures or uploads front and back photos of a raw Pokémon card (e.g., Base Set Charizard `4/102`)
- **THEN** the identification pipeline returns `category="CARD"`, `card_game="Pokémon"`, `set_name="Base Set"`, `card_number="4/102"`, `rarity="Holo Rare"`, and `metal_type="NONE"`

#### Scenario: Identifying a Magic: The Gathering or Sports card
- **WHEN** a user captures or uploads photos of an MTG or sports trading card
- **THEN** the identification pipeline extracts the card title, set/year, card number, parallel/foil finish, and assigns `category="CARD"` with the corresponding `card_game`

### Requirement: Card grading slab label and cert extraction
The system SHALL detect and parse third-party card grading slabs (`PSA`, `BGS`, `CGC`, `SGC`, `TAG`) from slab label OCR, barcodes, and QR codes, extracting `grading_service`, `cert_number`, `grade`, and underlying card metadata.

#### Scenario: Scanning a PSA-graded Pokémon card slab
- **WHEN** a user scans a PSA-slabbed Pokémon card with visible label and barcode
- **THEN** the system extracts `grading_service="PSA"`, `cert_number`, numeric `grade` (e.g., `10` or `9`), and populates `card_game`, `set_name`, and `card_number` while setting `category="SLAB"`

### Requirement: Collapsible item details accordion on Scan & Add
The Scan & Add page (`/scan`) SHALL enclose the entire item metadata form below the camera and photo intake card inside a collapsible accordion dropdown that starts collapsed by default, supports manual expand/collapse without losing field values, and automatically expands when photo identification returns populated item details.

#### Scenario: Scan page loads with item details collapsed
- **WHEN** a user navigates to `/scan`
- **THEN** the camera and photo intake controls are immediately visible at the top and the item details form below them is collapsed inside an accordion toggle (`aria-expanded="false"`), while any error banners remain visible outside the accordion

#### Scenario: Accordion auto-opens after identification returns info
- **WHEN** the user captures or uploads photo(s), triggers **Identify with AI** (manually or automatically upon pairing Front and Back), and identification returns a candidate with populated metadata
- **THEN** the system populates the item form fields and automatically expands the item details accordion (`aria-expanded="true"`) so the user can review and save immediately

#### Scenario: Accordion stays collapsed when identification returns empty fallback
- **WHEN** **Identify with AI** errors or returns an empty candidate with no populated metadata fields
- **THEN** the item details accordion remains in its current collapsed state while surfacing the error or fallback notice above it, allowing the user to retry identification or expand the accordion manually

#### Scenario: Manual toggle preserves form state
- **WHEN** a user clicks the item details accordion header to expand it for manual entry or collapses and re-expands it after editing fields
- **THEN** the accordion toggles visibility cleanly and preserves all entered or identified form values

### Requirement: On-green piece identification
The system SHALL accept downscaled viewfinder stills from soft-assist on-green triggers and return piece-level identification candidates (title, year/issuer/set/brand when known, category hints, and a suggested taxonomy path) using the existing local-first identify cascade.

#### Scenario: Grounded candidate with taxonomy path
- **WHEN** a green/steady still is identified with sufficient grounded confidence
- **THEN** the response includes editable intake fields and a suggested taxonomy path under the hierarchical taxonomy

#### Scenario: Low confidence yields no auto path create
- **WHEN** identify confidence is below the grounded threshold
- **THEN** the system returns candidates without forcing taxonomy node creation or mandatory intake overwrite

### Requirement: Best-of-both face merge for intake prefill
When Obverse/Front and Reverse/Back identifies both exist for the same capture session, the system SHALL merge field-level results by confidence (best-of-both), prefer cert/barcode/OCR-backed slab or card label data from the face that carries them, and surface conflicts on intake for user resolution. The system SHALL prefill intake from the merge and SHALL NOT auto-create a vault item from identify alone.

#### Scenario: Slab label face wins cert fields
- **WHEN** Front identify extracts an NGC cert and Back identify resolves the coin design
- **THEN** merged prefill includes the cert from Front and design/title contributions from Back

#### Scenario: Conflicting year surfaced
- **WHEN** Front and Back identifies disagree on year with similar confidence and neither is OCR-grounded uniquely
- **THEN** intake shows both values as a conflict for the user to choose

#### Scenario: Prefill without auto-create
- **WHEN** merge completes successfully
- **THEN** intake fields are populated for review and save, and no collection item is created until the user confirms save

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

### Requirement: Identify candidates retain static-enriched specification fields
The system SHALL include enrichable specification fields from a confident local static reference match on the identification candidate returned to clients—including mintage, mint mark, composition, diameter, thickness, edge, designer, catalog numbers, key-date flag, and variety/error candidates when present—so scan review and save can persist them.

#### Scenario: Static match specs appear on identify response
- **WHEN** identify resolves a local static match that includes diameter and composition
- **THEN** the candidate payload includes those specification fields (not only title/category identity)

#### Scenario: Variety candidates included for review
- **WHEN** the static match includes major variety candidates for the date/mint
- **THEN** the identify candidate exposes those candidates for user confirmation without requiring a second reference lookup

### Requirement: Saved intake writes enriched candidate specs to the item
The system SHALL, when creating an item from an identification candidate, copy non-empty enrichable specification fields from the candidate onto the new item and set `specs_provenance` for those fields, skipping any values the user cleared or overrode as USER during review.

#### Scenario: Scan save persists mintage from enriched candidate
- **WHEN** a user confirms a scan candidate that includes mintage from static enrichment and does not clear it
- **THEN** the created item stores that mintage with static (non-USER) provenance

### Requirement: Stamped fractional weight is kept
When intake reads a stamped weight from 1/2000 troy ounce through 1 kilogram or heavier, the system SHALL save that weight and unit on the item. It SHALL NOT replace a stamped fraction with 1 troy ounce or with zero.

#### Scenario: Photo shows 1/2000 ozt
- **WHEN** identification reads a stamp of 1/2000 ozt on a gold round
- **THEN** the saved item weight is 0.0005 troy ounces of gold

### Requirement: Raw capsule and flip coins do not inherit spurious slab certs
When vision identification classifies an item as a raw coin (`category != "SLAB"` and `grading_service == "NONE"`), candidate normalization SHALL clear `cert_number` and `slab_designation` even if a stray `barcode_hint` or hallucinated cert is present, and mobile scan review SHALL NOT enable graded slab mode or default to `PCGS` without a valid non-`NONE` grading service or `SLAB` category.

#### Scenario: Raw coin in round capsule with stray barcode hint
- **WHEN** a raw 1889 Morgan Dollar in a round acrylic capsule is identified with `category="COIN"`, `grading_service="NONE"`, and a spurious `barcode_hint`
- **THEN** normalized `cert_number` and `slab_designation` are empty and scan review keeps graded slab mode disabled

### Requirement: Silverback intake fills silver weight
When identification recognizes a Silverback, the system SHALL apply the published silver weight for that denomination. It SHALL NOT apply the Goldback gold formula of denomination divided by 1000.

#### Scenario: Silverback is recognized
- **WHEN** identification recognizes a Silverback denomination that has a published silver weight
- **THEN** the candidate metal is silver and the weight is that published silver weight

### Requirement: Skip Back option for single-sided photo upload intake
The system SHALL allow users uploading a single Front (Obverse) photo in the Scan & Add upload flow to skip adding a Back (Reverse) photo for Coins, Slabs, and Paper Notes, the categories whose Web upload flow requires a Back (Reverse) photo, unlocking AI identification and item saving without requiring a second photo.

#### Scenario: Prompt for Back photo with Skip Back action on single-sided upload
- **WHEN** a user uploads a single Front (Obverse) photo of a Coin, Slab, or Paper Note in the Web Scan & Add upload flow
- **THEN** the system displays an optional prompt to add a Back (Reverse) photo alongside an explicit **Skip Back** button rather than permanently blocking identification and saving

#### Scenario: Clicking Skip Back triggers identification and unlocks Save
- **WHEN** a user with only a Front (Obverse) photo staged on upload clicks **Skip Back**
- **THEN** the system clears the missing-back gate, triggers AI identification on the staged Front photo (when not already identifying), and enables saving the item with a single photo

#### Scenario: Other categories are not gated by a Back photo
- **WHEN** a user uploads a single photo of a card, bar, round, or other item in the Web Scan & Add upload flow
- **THEN** the system shows no Back (Reverse) prompt or Skip Back button, and **Identify with AI** is not blocked by a missing Back photo

#### Scenario: Adding a Back photo or clearing photos resets Skip Back state
- **WHEN** a user who clicked **Skip Back** later uploads a Back (Reverse) photo or removes all staged photos
- **THEN** the system clears the skip-back state so subsequent uploads follow normal two-sided prompting

### Requirement: OpenAI and Anthropic Claude BYOK multimodal AI appraisal
The system SHALL support workspace BYOK `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` credentials in the multimodal AI appraisal pipeline so users can run AI-assisted valuation, raw grade estimation, and spec inference using OpenAI or Anthropic Claude when Gemini is unconfigured or unavailable.

#### Scenario: Multimodal appraisal via OpenAI BYOK key
- **WHEN** an item appraisal invokes AI estimation and the workspace has `OPENAI_API_KEY` configured (and Gemini is absent or fails)
- **THEN** the system sends item metadata and available item photos to OpenAI, normalizes the structured JSON appraisal response, and records `ai_provider` as `OPENAI` in the valuation payload

#### Scenario: Multimodal appraisal via Anthropic Claude BYOK key
- **WHEN** an item appraisal invokes AI estimation and the workspace has `ANTHROPIC_API_KEY` configured (and Gemini/OpenAI are absent or fail)
- **THEN** the system sends item metadata and available item photos to Anthropic's Messages API, normalizes the structured JSON appraisal response, and records `ai_provider` as `CLAUDE` in the valuation payload

#### Scenario: Quota cooldown and sanitized error handling for OpenAI and Claude
- **WHEN** OpenAI or Anthropic returns HTTP 429 or an upstream error during identification or appraisal
- **THEN** the system activates a short workspace-scoped cooldown for that provider, sanitizes any secret or header details from error messages, and continues cascading to the next configured provider within the request deadline

### Requirement: Live cert lookup before any LLM
When barcode or OCR yields a valid grading service and cert number, the system SHALL look up that cert through the unified grading authority registry before any text or vision model (Stage A). A verified grade plus a title, year, denomination, or catalog number SHALL finish as `CERT_LOOKUP` with full normalized authority fields. A verification URL alone or `UNVERIFIED` result SHALL continue the cascade. Services without an active API or sanctioned public endpoint SHALL NOT be scraped with anti-bot circumvention and SHALL NOT fail the request.

#### Scenario: PCGS facts identify the slab without Vision AI
- **WHEN** OCR reads a PCGS cert number and the PCGS lookup returns a grade and a year or denomination (even without a price guide value)
- **THEN** the identify response uses `CERT_LOOKUP`, sets `cert_verification_status` to `VERIFIED`, includes all normalized grade, identity, designation, population, and cert fields, and makes no vision or text-model request

#### Scenario: Verification URL alone continues the cascade
- **WHEN** the lookup returns only an official verification URL with status `UNVERIFIED`
- **THEN** the candidate keeps the cert number and URL, and identification continues to the text-only or Vision AI tier

#### Scenario: NGC without an API does not error
- **WHEN** OCR reads an NGC cert and no NGC API credential is configured (or the sanctioned endpoint blocks the request)
- **THEN** identification does not bypass anti-bot controls or scrape NGC, keeps the cert fields and static verification URL attached with status `UNVERIFIED`, and continues the cascade

#### Scenario: Live lookup is skipped near the deadline
- **WHEN** fewer than `8.0` seconds remain in the `35.0`-second identify budget before Stage A lookup
- **THEN** the system skips the live cert HTTP call and continues the cascade

#### Scenario: Authenticity still runs
- **WHEN** a cert lookup fully identifies the slab
- **THEN** the response still includes the local authenticity status and warnings

### Requirement: Static instructions precede item-specific content
For Gemini, OpenAI, and Anthropic identification and AI appraisal calls, the system SHALL send static instructions as a byte-stable prefix and SHALL place item metadata, OCR text, and images after that prefix. The normalized JSON contract SHALL stay the same.

#### Scenario: Two appraisals share the instruction prefix
- **WHEN** two items are appraised with the same provider and model
- **THEN** the static instruction prefix is byte-identical and the item facts differ only after that prefix

#### Scenario: Normalized keys are unchanged
- **WHEN** a cached-prefix request succeeds
- **THEN** the app accepts the same JSON keys it accepts today, including the valuation range and identify candidate fields

### Requirement: Anthropic caches only the static system text
Anthropic identification and appraisal requests SHALL set an explicit ephemeral cache breakpoint on the static system text only, using the default 5-minute TTL. The breakpoint SHALL NOT be placed on image blocks, and the request SHALL NOT ask for a 1-hour TTL.

#### Scenario: Anthropic breakpoint stops before the photos
- **WHEN** an Anthropic identification request includes photos
- **THEN** the cache breakpoint is on the static system text and the image blocks come after it

### Requirement: OpenAI and Gemini use implicit prefixes only
OpenAI requests for `gpt-4o` and `gpt-4o-mini` SHALL rely on implicit prefix caching and SHALL NOT send `prompt_cache_options`. Gemini 2.5 requests SHALL rely on implicit caching of a stable system instruction and SHALL NOT create explicit cached-content resources.

#### Scenario: GPT-4o mini request omits explicit cache options
- **WHEN** an appraisal calls `gpt-4o-mini`
- **THEN** the body has a leading system message and no `prompt_cache_options` field

#### Scenario: Gemini request does not create a cache resource
- **WHEN** a Gemini 2.5 identification or appraisal runs
- **THEN** the client does not call the cached-content create API

### Requirement: Groq and OpenRouter cache flags stay provider-specific
Groq requests SHALL NOT send `cache_control`. OpenRouter requests SHALL send `cache_control` only when the selected model is an Anthropic model.

#### Scenario: Groq vision request has no cache control field
- **WHEN** the client calls Groq for vision or text
- **THEN** the JSON body does not contain `cache_control`

#### Scenario: OpenRouter Llama request has no Anthropic breakpoint
- **WHEN** the selected OpenRouter model is not an Anthropic model
- **THEN** the request does not include `cache_control`

### Requirement: Cache setup never fails the collector request
If a provider rejects the cache breakpoint with HTTP 400, the system SHALL retry that request once without the breakpoint. The system SHALL NOT pad a prompt to reach a provider token floor. Cache usage counters SHALL be logged without the API key and SHALL NOT be shown to collectors.

#### Scenario: HTTP 400 on the breakpoint retries once
- **WHEN** Anthropic returns HTTP 400 because of `cache_control`
- **THEN** the system retries the same prompt once without `cache_control` and returns the normalized result

#### Scenario: Short prompt is sent as-is
- **WHEN** the static prefix is below the provider's cache minimum
- **THEN** the system sends the original prompt and does not append filler text

#### Scenario: Logs omit the secret
- **WHEN** a response includes cache-read token counts
- **THEN** the log line may include those counts and the model name, and it does not include the API key

### Requirement: Circulating coin in a 2x2 is that coin
Identification of a circulating US coin in a 2x2 SHALL return that coin as category `COIN`, with its year, denomination, and series. It SHALL NOT apply bullion fineness or troy weight from the flip. Notes SHALL record the 2x2 holder.

#### Scenario: 1979 Lincoln cent is not a dollar and not bullion
- **WHEN** identify runs on the front and back of a 1979 Lincoln Memorial cent in a 2x2
- **THEN** the candidate year is 1979, the denomination is 1 cent, the series is Lincoln Memorial Cent, the category is `COIN`, the metal is not gold or silver, and the title is not a Susan B. Anthony dollar or a bullion round

#### Scenario: Obscured ONE CENT does not become silver
- **WHEN** 1979 and a Lincoln or Memorial design are visible, `ONE CENT` is glare-obscured, and a model or OCR pass returns silver or a dollar
- **THEN** the normalized candidate stays a Lincoln cent and does not keep a precious-metal weight or fineness

#### Scenario: Unreadable mint mark is not invented
- **WHEN** a 1979 cent shows no legible mint mark
- **THEN** the candidate does not invent an S proof or a Type 1 versus Type 2 variety

#### Scenario: Bullion in a flip still reads the holder
- **WHEN** the piece is a round or bar in a 2x2 and the flip or stamp shows fineness and weight with no circulating denomination
- **THEN** metal, weight, and purity from those notations are kept

#### Scenario: Holder note does not replace the title
- **WHEN** a circulating coin in a 2x2 is identified
- **THEN** notes record that the coin is housed in a 2x2 and the title remains the coin

### Requirement: Platform Gemini allowance when the vault has no vision key
With no usable vision BYOK credential, identification SHALL run Stage 2A server-only Platform Gemini (with the static instruction prefix) **only as the last-resort platform VLM** after deterministic tiers (`CACHE`, `CERT_LOOKUP`, `LOCAL_CATALOG`, `COLLECTION_LEARNING`), Stage 2B (`VISUAL_EMBEDDING`), and Stage 2C (`PLATFORM_OLLAMA`) do not return a confident, grounded candidate. AI appraisal SHALL continue to use Platform Gemini when no BYOK credential is configured. BYOK, `CERT_LOOKUP`, cache hits, `VISUAL_EMBEDDING`, `PLATFORM_OLLAMA`, `ai_gate` skips, and provider errors SHALL NOT consume allowance. A missing key SHALL fail closed. Self-host mode SHALL NOT meter calls. The key SHALL NOT leak to responses or logs.

#### Scenario: Free user without a key gets a platform identification
- **WHEN** a Free owner with no vision BYOK and remaining allowance identifies a photo while `PLATFORM_GEMINI_API_KEY` is set and neither Stage 2B nor Stage 2C resolves it
- **THEN** the system calls platform Gemini with the static instruction prefix, returns candidates, and decrements the remaining allowance by one

#### Scenario: Stage 2B miss and Stage 2C failure fall through to Stage 2A
- **WHEN** a Free owner with no vision BYOK and remaining allowance scans an item that misses deterministic tiers, Stage 2B, and Stage 2C (unconfigured, in cooldown, failed, or low confidence) while `PLATFORM_GEMINI_API_KEY` is set
- **THEN** identification invokes Stage 2A Platform Gemini with the static instruction prefix and any Stage 2B visual hints in the user prompt, returns the candidate, and decrements the remaining allowance by one

#### Scenario: Any saved vision BYOK key bypasses the meter
- **WHEN** the vault has a Gemini, OpenAI, Anthropic, Groq, OpenRouter, or Ollama BYOK credential and the user identifies a photo
- **THEN** the system uses the BYOK cascade and the platform allowance is unchanged

#### Scenario: Cert lookup, cache hits, and gate-skipped appraisals do not burn a unit
- **WHEN** identification finishes via `CERT_LOOKUP` or cache, or appraisal is skipped by `ai_gate` or served from `appraisal-result-cache`
- **THEN** no platform Gemini call is made and the owner's platform allowance is unchanged

#### Scenario: Deterministic, visual embedding, and platform Ollama resolutions do not burn a unit
- **WHEN** identification finishes via `CERT_LOOKUP`, cache, `LOCAL_CATALOG`, `COLLECTION_LEARNING`, `VISUAL_EMBEDDING`, or `PLATFORM_OLLAMA`, or appraisal is skipped by `ai_gate` or served from `appraisal-result-cache`
- **THEN** no Platform Gemini call is made and the owner's platform allowance is unchanged

#### Scenario: Provider failure does not burn a unit
- **WHEN** Platform Gemini returns HTTP 429 or the call times out
- **THEN** the allowance is unchanged and the client receives the existing sanitized provider error

#### Scenario: Missing platform key does not fake a match
- **WHEN** the vault has no vision BYOK and neither Stage 2C nor `PLATFORM_GEMINI_API_KEY` resolves the item
- **THEN** identification does not return platform-Gemini candidates and falls back cleanly to `OCR_CATALOG` or manual entry

### Requirement: Local visual embedding narrowing and short-circuit (Stage 2B)
The system SHALL support an optional CPU-based ONNX visual embedding tier querying a deployment-wide, tenant-safe reference index (`pgvector` on Postgres; NumPy cosine fallback on SQLite). High-similarity matches passing the confidence gate with grounded OCR/barcode fields SHALL resolve as `VISUAL_EMBEDDING` without calling a VLM or consuming allowance; partial matches SHALL inject top-K hints into the user prompt only. Missing weights or an empty index SHALL degrade as a no-op.

#### Scenario: High-similarity visual match with grounded OCR short-circuits locally
- **WHEN** Stage 2B finds a top-1 reference match meeting the category's calibrated similarity and margin thresholds (defaults `>= 0.90` and `>= 0.06`), and OCR/barcode supplies the required category instance fields so `evaluate_confidence_gate()` passes
- **THEN** identification returns `provider_used: "VISUAL_EMBEDDING"`, makes zero VLM calls, and does not decrement the owner's monthly platform vision allowance

#### Scenario: Visual narrowing hit enriches downstream VLM user prompt
- **WHEN** Stage 2B finds top-K reference matches with cosine similarity `>= 0.75` that do not pass the local short-circuit gate (e.g., missing date, mint mark, or serial number)
- **THEN** identification attaches up to 3 visual similarity candidates to the user prompt text (leaving the static `IDENTIFICATION_PROMPT` system prefix unchanged) and continues to Stage 2C, BYOK, or Stage 2A

#### Scenario: Missing ONNX model or empty index degrades cleanly
- **WHEN** `VISUAL_EMBEDDING_MODEL_PATH` is unset/missing or the `VisualReferenceEmbedding` table is empty
- **THEN** Stage 2B returns no match without raising an error, logs at debug level, and continues the identification cascade normally

#### Scenario: Shared visual index isolates tenant data
- **WHEN** embeddings are queried or indexed in `VisualReferenceEmbedding`
- **THEN** stored rows contain only normalized embedding vectors, `model_version`, `side`, and canonical reference metadata (`reference_key`, `category`, `series`, `title`) with no workspace IDs, user image blobs, or instance serial/cert numbers

### Requirement: Platform self-hosted Ollama VLM tier before cloud fallback (Stage 2C)
For vaults without vision BYOK, when `PLATFORM_OLLAMA_URL` is configured, the system SHALL invoke the SSRF-validated, IP-pinned server Ollama VLM (`PLATFORM_OLLAMA_VISION_MODEL`, default `qwen2.5vl:7b`) before calling metered Platform Gemini. Stage 2C SHALL use Stage 2B hints plus OCR/barcodes, run Stage B cert confirmation, apply a Redis cooldown (`60s` default) on failures, reserve deadline budget for Stage 2A, escalate low-confidence reads, and NOT consume monthly allowance.

#### Scenario: Non-BYOK vault resolves via Platform Ollama without cloud cost
- **WHEN** a vault with no vision BYOK runs identification while `PLATFORM_OLLAMA_URL` is reachable and Stage 2C returns a titled candidate with `ai_confidence >= 0.70`
- **THEN** identification returns `provider_used: "PLATFORM_OLLAMA"`, does not call Platform Gemini, and leaves the owner's monthly platform vision allowance unchanged

#### Scenario: Platform Ollama failure triggers cooldown and falls back to Platform Gemini
- **WHEN** Stage 2C encounters a connection error, timeout, or HTTP 5xx response and `PLATFORM_GEMINI_API_KEY` is configured
- **THEN** the system records a short Redis circuit-breaker cooldown (`60s` default) for `PLATFORM_OLLAMA` and immediately falls through to Stage 2A (`PLATFORM_GEMINI`) within the `35.0s` request deadline

#### Scenario: Low-confidence Platform Ollama output escalates to Platform Gemini
- **WHEN** Stage 2C returns a candidate with an empty title or `ai_confidence < 0.70` and `PLATFORM_GEMINI_API_KEY` is configured with remaining deadline budget
- **THEN** identification discards the weak Stage 2C guess and escalates to Stage 2A (`PLATFORM_GEMINI`)

#### Scenario: Stage 2C reserves deadline budget for Stage 2A
- **WHEN** `PLATFORM_GEMINI_API_KEY` is configured and fewer than `10.0s` remain before the `35.0s` identify deadline
- **THEN** Stage 2C is skipped so Stage 2A retains sufficient budget to complete the request

#### Scenario: Post-extraction cert confirmation runs on Platform Ollama slab hits
- **WHEN** Stage 2C extracts a valid `grading_service` and `cert_number` not yet confirmed in Stage A
- **THEN** Stage B authority confirmation executes within the remaining deadline and merges authoritative slab fields

#### Scenario: BYOK vaults bypass Stage 2C
- **WHEN** a vault has any saved vision BYOK credential (`GEMINI`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or `OLLAMA_URL`)
- **THEN** identification skips Stage 2C (`PLATFORM_OLLAMA`) and Stage 2A (`PLATFORM_GEMINI`) and executes the vault's BYOK cascade

### Requirement: Exhausted platform allowance is a plan limit
When the owner has used the monthly allowance, a platform identification or platform AI appraisal SHALL fail with HTTP 402 and code `PLATFORM_VISION_QUOTA`, including `current_usage`, `limit`, and the UTC reset time. The item SHALL NOT be blocked from manual save. The scan UI SHALL show remaining allowance before the user spends a scan when the platform path will be used.

#### Scenario: Eleventh Free platform scan in the same month
- **WHEN** a Free owner has already recorded 10 successful platform units in the current UTC month and starts another platform identification
- **THEN** the API returns HTTP 402 `PLATFORM_VISION_QUOTA` and does not call Gemini

#### Scenario: Allowance resets the next month
- **WHEN** the UTC month rolls over
- **THEN** the owner's consumed platform units for the new month start at zero

### Requirement: Init ID uses non-AI knowledge before Vision AI
After image-hash, barcode/QR, and OCR, identify SHALL query global learnings and static packs before text-LLM or Vision AI. A confident grounded hit SHALL resolve without Vision AI. Non-BYOK workspaces SHALL still read the shared learning pool.

#### Scenario: OCR plus global learning identifies without Vision AI
- **WHEN** OCR extracts a year and denomination that match a global learning or static pack row for a known coin identity
- **THEN** identify returns that candidate without calling Vision AI

#### Scenario: Non-BYOK vault benefits from community learning
- **WHEN** a workspace without vision BYOK identifies an item whose set or identity was previously learned into the global cache by another vault’s BYOK contribution
- **THEN** identify may resolve from the global cache/static pack without Vision AI and without requiring BYOK on the current vault

#### Scenario: Vision AI only after non-AI miss
- **WHEN** image-hash, OCR, cert, global learnings, and static packs cannot confidently resolve the item
- **THEN** the system may escalate to text-only LLM and/or Vision AI per the existing cascade rules

### Requirement: Double-pocket plastic 2x2 flip and collector shorthand parsing
The system SHALL distinguish cardboard 2x2 flips from plastic 2x2 flips during Vision/OCR intake, isolate adjacent paper insert tags in double-pocket flips from the coin subject, and parse standard collector shorthand (date/mint, grade, VAM/FS variety, cost) into structured notes/metadata.

#### Scenario: Separating paper insert tag in a double-pocket plastic flip
- **WHEN** a user photographs a coin inside a double-pocket plastic 2x2 flip alongside a handwritten paper insert in the second pocket
- **THEN** cropping centers on the coin rather than the paper tag, and OCR extracts the tag's grade/variety/price hints without misclassifying the paper tag as a banknote

#### Scenario: Detecting potential PVC flip from visual cues
- **WHEN** Vision identifies a soft, cloudy, or green-tinted vinyl 2x2 flip
- **THEN** it flags the holder material as `"PVC"` so the item receives a preservation alert after intake

### Requirement: Assay card, OGP clamshell, and Details slab recognition
The system SHALL recognize sealed assay cards (CertiPAMP, Valcambi, Perth CertiCard, RCM), US Mint OGP boxes/clamshells, and `Details`/`Genuine` slab labels without misreporting `Details` grades as straight numeric grades.

#### Scenario: Reading a PCGS or NGC Details slab label
- **WHEN** Vision/OCR reads a slab label containing `"UNC DETAILS"`, `"CLEANED"`, `"AU DETAILS"`, or `"GENUINE"`
- **THEN** `grade` preserves the `Details`/`Genuine` designation and sets `is_details_grade=True` rather than stripping it to a straight numeric grade

### Requirement: Post-extraction slab cert confirmation and authoritative merge
When `OCR_TEXT` or Vision AI returns a candidate with a valid `grading_service` and `cert_number` that was not already confirmed in Stage A, the system SHALL invoke the grading authority registry (Stage B) if at least `5.0` seconds remain in the identify deadline, merge authoritative facts over AI/OCR guesses, and protect verified slabs from heuristic normalizer overrides.

#### Scenario: Post-Vision confirmation overrides misidentified slab title and denomination
- **WHEN** Vision AI extracts an NGC cert number with a misidentified title or denomination and Stage B returns `VERIFIED` facts for that cert
- **THEN** authoritative fields (title, year, denomination, mint mark, series, variety, grade, designation, composition, catalog numbers, population, and verification URL) override the AI guess, `cert_verification_status` is set to `VERIFIED`, and heuristic normalizers do not overwrite verified fields

#### Scenario: Post-extraction NOT_FOUND preserves candidate with warning
- **WHEN** Stage B returns `NOT_FOUND` for an extracted cert number
- **THEN** the response keeps the AI/OCR candidate and photos, sets `cert_verification_status` to `NOT_FOUND`, and attaches a non-blocking verification warning

#### Scenario: Post-extraction MISMATCH exposes authoritative facts and discrepancy warning
- **WHEN** Stage B returns `VERIFIED` facts that materially conflict with the AI/OCR grade or identity
- **THEN** the candidate applies authoritative facts, marks `cert_verification_status` as `MISMATCH`, and includes discrepancy warnings describing the conflict

#### Scenario: Stage B timeout or insufficient budget degrades to UNVERIFIED
- **WHEN** fewer than `5.0` seconds remain in the identify deadline or the Stage B HTTP call times out or is blocked
- **THEN** the response returns the AI/OCR candidate immediately with `cert_verification_status` set to `UNVERIFIED` and the static official verification URL intact

### Requirement: Universal serial number extraction across item categories
Vision identification and local OCR SHALL transcribe any clearly legible serial number, control number, or numbered edition on paper currency, bullion bars, coins, rounds, medals, CoA/assay cards, trading cards, and slabs into `serial_number` (separate from `cert_number`).

#### Scenario: Labeled serial number on a bar or CoA is extracted by local OCR
- **WHEN** local OCR reads a labeled serial number (`SERIAL`, `SERIAL NO`, `S/N`, `SN`) on a non-banknote item
- **THEN** `serial_number` is populated without misclassifying the item as `PAPER`

### Requirement: Identify responses attach deterministic spot checks
The Vision/OCR identify pipeline SHALL enrich matched and AI-identified candidates with deterministic `spot_checks` and `variety_candidates` from the static corpus before returning them to the client.

#### Scenario: Static match and Vision enrichment both carry spot_checks
- **WHEN** an item is identified via `LOCAL_CATALOG` or enriched via `_enrich_candidate_from_catalog`
- **THEN** the returned candidate includes `spot_checks` derived from the compiled static knowledge base without calling external APIs

### Requirement: Deterministic confidence gate, structured telemetry, and BYOK escalation guardrail
Local and server identification pipelines SHALL short-circuit before Vision AI / BYOK ONLY when `local_confidence >= 0.88` AND category identity fields are resolved, SHALL return `{ gate_decision, local_confidence, escalation_reasons[] }`, SHALL gate `OCR_TEXT` returns on `ai_confidence >= 0.70`, SHALL offer a one-tap `"Escalate to Vision AI anyway"` override, and SHALL support an optional BYOK pre-escalation guardrail via `allow_ai_escalation`.

#### Scenario: Low-confidence static match escalates instead of blocking Vision AI
- **WHEN** `match_static_reference()` returns a partial keyword match with `confidence = 0.62` or missing `year`
- **THEN** the gate does NOT short-circuit as `LOCAL_PASS`; it returns `escalation_reasons` including `"LOW_CONFIDENCE"` / `"MISSING_YEAR"` and escalates (or returns `DEFERRED_OFFLINE` when `allow_ai_escalation = false`)

#### Scenario: User forces Vision AI override on a local pass
- **WHEN** a user taps `"Escalate to Vision AI anyway"` after a `LOCAL_PASS`
- **THEN** the client resubmits with `force_vision_ai = true`, recording `escalation_reasons = ["USER_FORCED_AI"]` and running Vision AI

#### Scenario: BYOK confirmation guardrail prevents unexpected paid calls
- **WHEN** a workspace enables `"Ask before paid BYOK Vision escalation"` and local matching falls below `0.88`
- **THEN** the request pauses with `gate_decision = DEFERRED_OFFLINE` and `escalation_reasons`, prompting the user before invoking a paid BYOK Vision model

### Requirement: Corpus facts in scan preview
Preview candidates resolved to a corpus issue SHALL include that issue's available facts. Candidate context sent to AI SHALL be placed only in the per-request portion of the prompt.

#### Scenario: Cache-safe prompt
- **WHEN** identification escalates with candidates
- **THEN** the static instruction prefix is unchanged and candidates are in the per-request content

### Requirement: Adaptive multi-pass ROI and CLAHE OCR preprocessing
The system SHALL run a conditional high-resolution slab-label crop whenever slab cues appear, a bilateral-filtered CLAHE pass for stamped metallic serials (such as Geiger silver bar backs), and targeted ROI passes for banknote/COA/card text within the bounded OCR time budget.

#### Scenario: Geiger silver bar back serial extracted via CLAHE pass
- **WHEN** front or back photos indicate a Geiger or bullion assay bar and standard OCR misses the stamped serial
- **THEN** the OCR pipeline applies bilateral denoising and CLAHE contrast enhancement across uploaded faces and extracts the stamped serial number into `serial_number`

#### Scenario: Slab label re-read at high resolution even when year is present
- **WHEN** full-frame OCR detects a grading service (`PCGS`, `NGC`, `PMG`, `ANACS`, `ICG`, `CACG`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`)
- **THEN** the pipeline still executes the high-resolution label crop within the remaining OCR deadline to capture mint marks, designations, varieties, and `Details` reasons

### Requirement: Slab grade, surface modifier, variety, and error label parsing
The system SHALL parse printed/handwritten slab and 2x2 flip labels into `mint_mark`, `strike_designation` (`FS`, `FB`, `FSB`, `FBL`, `FH`, `PL`, `DMPL`, `DPL`, `CAM`, `DCAM`, `UCAM`), `color_designation` (`RD`, `RB`, `BN`), `is_details_grade`, `details_reason`, `surface_problems`, `variety`, and `error_type`.

#### Scenario: Details slab with strike and problem reason parsed
- **WHEN** OCR reads `"1921-D MORGAN $1 UNC DETAILS CLEANED"` on a slab label
- **THEN** the candidate sets `mint_mark="D"`, `is_details_grade=true`, `details_reason="CLEANED"`, and `surface_problems=["CLEANED"]`

#### Scenario: Mint error and die variety parsed from label
- **WHEN** OCR reads `"VAM-14"` or `"OFF-CENTER 15% MINT ERROR"` on a slab or 2x2 flip
- **THEN** the candidate populates `variety` or `error_type` accordingly

### Requirement: Expanded paper banknote, COA, mintage, and trading card OCR parsing
The system SHALL parse world and US banknote serials, star notes, `friedberg_number`, and `pick_number`; parse COA/packaging `mintage` and numbered edition ratios (`X/Y`); and parse alphanumeric trading card numbers, `set_code`, `card_edition`, and `rarity`.

#### Scenario: COA mintage and numbered copy extracted
- **WHEN** OCR reads `"Certificate of Authenticity ... Mintage: 2,500 ... #142/2500"`
- **THEN** the candidate sets `mintage=2500` and `serial_number="142/2500"` without treating it as a trading card number

#### Scenario: PMG banknote label populates Friedberg and Pick numbers
- **WHEN** OCR reads `"Fr. 1900-B"` or `"Pick# 123a"` on a banknote slab
- **THEN** the candidate populates `friedberg_number` or `pick_number` alongside `serial_number`

### Requirement: Complete OCR-to-candidate and scan-form field routing
The system SHALL preserve all OCR-extracted fields through `_merge_ocr_hints_into_parsed()`, `merge_identify_faces()`, and `ScanAddPage` form hydration, filling empty fields without overwriting `USER`-locked edits.

#### Scenario: All extracted OCR fields populate scan review form
- **WHEN** local OCR or combined identification returns `mint_mark`, `strike_designation`, `color_designation`, `details_reason`, `surface_problems`, `variety`, `error_type`, `mintage`, `friedberg_number`, `pick_number`, `cac_sticker`, or `slab_stickers`
- **THEN** `ScanAddPage` maps every returned field into the editable scan form state

### Requirement: Slab cropper isolates centered holders on textured or glare-lit mats
The backend slab extractor (`extract_coin_and_slab_images` / `detect_subject_crop_box`) SHALL isolate centered rectangular graded slabs even when surrounded by textured/reflective desk mats or peripheral desk edges, and SHALL orient 180-degree upside-down slab photos upright when label/barcode features appear in the lower half.

#### Scenario: Centered slab on reflective carbon-fiber desk mat is cropped
- **WHEN** an uncropped `1536x2048` photo of a PCGS/NGC slab on a reflective desk mat is processed
- **THEN** the backend returns a cropped slab image tightly bounding the holder rather than falling back to the uncropped full frame

### Requirement: Idempotent vault photo and metadata hygiene repair
The backend SHALL provide a `repair_vault_hygiene` management command that re-crops/upright-orients uncropped or mis-oriented slab photos, cleans `.grade` suffixes from PCGS cert numbers, and corrects known metal/fine-weight/denomination mismatches against canonical coin specifications.

#### Scenario: Repair command fixes uncropped photos and erroneous melt weights
- **WHEN** `manage.py repair_vault_hygiene --workspace <id>` runs on a workspace with uncropped slab photos or clad coins carrying non-zero silver weight
- **THEN** uncropped photos are cropped and oriented upright, and erroneous metal/weight/denomination fields are corrected idempotently
