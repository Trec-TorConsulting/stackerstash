# Spec Delta

## MODIFIED Requirements

### Requirement: Multimodal Vision AI identification with fallback
The system SHALL identify items using a local-first cascade—checking image hash caches, decoding barcodes/QR codes, running local OCR, matching the static reference catalog, and, when that pass yields a valid grading service and cert number, performing a live grading-service lookup—before invoking a text-only LLM tier on rich OCR text or escalating to Vision AI when local, cert, and text tiers cannot **confidently and grounded** resolve the item. A text-only LLM result SHALL NOT finalize identification when its title, denomination, metal, purity, or weight claims are not supported by the OCR text or a static/catalog match.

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

## ADDED Requirements

### Requirement: Live cert lookup before any LLM
When barcode or OCR yields a valid grading service and cert number, the system SHALL look up that cert before any text or vision model. A grade plus a title, year, denomination, or catalog number SHALL finish as `CERT_LOOKUP`. A verification URL alone SHALL continue the cascade. Services without an API SHALL NOT be scraped or fail the request.

#### Scenario: PCGS facts identify the slab without Vision AI
- **WHEN** OCR reads a PCGS cert number and the PCGS lookup returns a grade and a year or denomination
- **THEN** the identify response uses `CERT_LOOKUP`, includes that grade and cert number, and makes no vision or text-model request

#### Scenario: Verification URL alone continues the cascade
- **WHEN** the lookup returns only an official verification URL
- **THEN** the candidate keeps the cert number and URL, and identification continues to the text-only or Vision AI tier

#### Scenario: NGC without an API does not error
- **WHEN** OCR reads an NGC cert and no NGC API credential is configured
- **THEN** identification does not scrape NGC and continues the cascade with the cert fields attached

#### Scenario: Live lookup is skipped near the deadline
- **WHEN** fewer than 10 seconds remain in the 35-second identify budget
- **THEN** the system skips the live cert HTTP call and continues the cascade

#### Scenario: Authenticity still runs
- **WHEN** a cert lookup fully identifies the slab
- **THEN** the response still includes the local authenticity status and warnings
