# Tasks

## 1. Request shape

- [x] 1.1 Send static identification and appraisal instructions as a system prefix, with item text, OCR, and images after it, for Gemini, OpenAI, and Anthropic. Verify a test that two different items produce byte-identical system text and different user content.
- [x] 1.2 Set Anthropic `cache_control` only on that system text, with the default 5-minute TTL and no 1-hour TTL. Do not send `prompt_cache_options` for `gpt-4o` or `gpt-4o-mini`. Do not create Gemini cached-content resources. Do not send `cache_control` to Groq, or to OpenRouter unless the model is Anthropic. Verify request-body tests for each of those cases.
- [x] 1.3 On HTTP 400 that names `cache_control`, retry once without it. Do not pad a short prefix. Log cache-read token counts without the API key. Verify a test that a 400 fixture retries once and the log assertion contains no `x-api-key` or `Bearer` value.
- [x] 1.4 Keep the existing JSON normalizer. Verify the current identify and appraisal normalizer tests still pass against a fixture response from the new message shape.

## Workflow follow-up

- No prompt padding and no Gemini cache objects. A prefix under the provider floor is a normal billed request.
