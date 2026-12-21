# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
