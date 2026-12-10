# Proposal

## Why

Identification and appraisal send the same long instruction text on every call, with the item facts and photos appended in one user message. None of the clients set a provider cache breakpoint. Anthropic, OpenAI, and Gemini will reuse a stable prefix when the request is shaped for it, and they ignore a prefix that is under the model floor. The responses must stay the same JSON the app already normalizes.

## What Changes

- Static instructions move to a system block that is byte-stable across calls. Item metadata, OCR text, and images come after that prefix.
- Anthropic gets an explicit `cache_control` breakpoint on the static system text only, default 5-minute TTL. The breakpoint is not placed on the image blocks, and the 1-hour TTL is not used.
- OpenAI `gpt-4o` / `gpt-4o-mini` keep implicit prefix caching via a leading system message. `prompt_cache_options` is not sent to those models.
- Gemini 2.5 keeps implicit caching via a stable `systemInstruction` and tools prefix. This change does not create `cachedContents` resources.
- Groq stays automatic. The client must not send `cache_control`. Only Groq's documented cached models (`openai/gpt-oss-120b` and `openai/gpt-oss-20b`) can hit; the current vision model is not one of them.
- OpenRouter gets `cache_control` only when the selected model is an Anthropic model. Other OpenRouter models rely on that provider's automatic caching.
- If a provider rejects `cache_control` with HTTP 400, the same request is retried once without it. A prefix under the model's token floor is billed as normal input and is not padded.
- Usage cache counters are logged. They are not shown to collectors and must not include the API key.

Assumption, from provider docs read for this change: Anthropic Sonnet 4-class minimum is 1,024 tokens; Gemini 2.5 implicit floor is 2,048 tokens; OpenAI pre-GPT-5.6 caching is implicit and the floor varies, historically 1,024. Cache reads are a fraction of input price (Anthropic about 0.1×, OpenAI about 0.5× on older models and 0.1× on GPT-5.6+, Gemini up to 0.1×). A 5-minute Anthropic write costs 1.25× input. Those floors mean a short prompt may not cache, which is acceptable.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vision-identification`: Provider requests for identification and AI appraisal use a cacheable static prefix without changing the normalized JSON contract.

## Impact

- `_call_anthropic_messages`, `_call_openai_compat_chat`, `_call_gemini_vision_model`, and the Gemini appraisal request in `backend/apps/vision/services.py`.
- No schema change. Ollama is unchanged because it has no equivalent cache API.
