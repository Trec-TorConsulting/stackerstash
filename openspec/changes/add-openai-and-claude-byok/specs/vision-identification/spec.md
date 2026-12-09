# Spec Delta

## MODIFIED Requirements

### Requirement: Multimodal Vision AI identification with fallback
The system SHALL identify items using a local-first cascade—checking image hash caches, decoding barcodes/QR codes, running local OCR, and matching the static reference catalog before invoking a text-only LLM tier on rich OCR text or escalating to Vision AI when local and text tiers cannot **confidently and grounded** resolve the item. A text-only LLM result SHALL NOT finalize identification when its title, denomination, metal, purity, or weight claims are not supported by the OCR text or a static/catalog match.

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
- **WHEN** local, OCR, and text-only tiers cannot confidently identify the item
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
