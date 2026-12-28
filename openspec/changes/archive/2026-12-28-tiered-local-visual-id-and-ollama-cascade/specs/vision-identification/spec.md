# Spec Delta

## ADDED Requirements

### Requirement: Local visual embedding narrowing and short-circuit (Stage 2B)
The system SHALL support an optional CPU-based ONNX visual embedding tier querying a deployment-wide, tenant-safe reference index (`pgvector` on Postgres; NumPy cosine fallback on SQLite). High-similarity matches passing the confidence gate with grounded OCR/barcode fields SHALL resolve as `VISUAL_EMBEDDING` without calling a VLM or consuming allowance; partial matches SHALL inject top-K hints into the user prompt only. Missing weights or an empty index SHALL degrade as a no-op.

#### Scenario: High-similarity visual match with grounded OCR short-circuits locally
- **WHEN** Stage 2B finds a top-1 reference match with cosine similarity `>= 0.90`, top-1 minus top-2 margin `>= 0.06`, and OCR/barcode supplies the required category instance fields so `evaluate_confidence_gate()` passes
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

## MODIFIED Requirements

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
