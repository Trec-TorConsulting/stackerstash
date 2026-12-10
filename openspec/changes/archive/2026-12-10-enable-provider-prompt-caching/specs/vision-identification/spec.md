# Spec Delta

## ADDED Requirements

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
