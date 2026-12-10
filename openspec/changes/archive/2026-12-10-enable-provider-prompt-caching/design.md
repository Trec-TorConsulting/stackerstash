# Design

## Context

See proposal.md. Provider docs checked for this change: Anthropic prompt caching uses an explicit `cache_control` breakpoint (default TTL 5 minutes, write at 1.25× input, read at about 0.1×). Automatic top-level `cache_control` caches through the last block, which would include unique photos. OpenAI caching for `gpt-4o` and `gpt-4o-mini` is implicit; `prompt_cache_options` is documented for GPT-5.6 and later. Gemini 2.5 implicit caching starts at 2,048 tokens and needs a stable prefix; explicit `cachedContents` is a stored resource with its own TTL and is out of scope. Groq caching is automatic, currently on `openai/gpt-oss-20b` and `openai/gpt-oss-120b`, and rejects manual cache controls. OpenRouter forwards `cache_control` for Anthropic models and otherwise caches automatically. Minimums are floors, not errors: a short prefix is billed as normal input.

Current clients put the entire prompt, including instructions and item text, in one user message. Anthropic also places images before that text.

## Goals / Non-Goals

**Goals:**

- Make the static instruction prefix identical across calls so a provider can reuse it.
- Keep today's normalized JSON.

**Non-Goals:**

- Padding prompts to cross 1,024 or 2,048 tokens.
- Explicit Gemini cache objects, Anthropic 1-hour TTL, or a cache warmer.
- Ollama changes.

## Decisions

1. **Message shape.** System (or Gemini `systemInstruction`) holds `IDENTIFICATION_PROMPT` or the appraisal rule text with no item fields interpolated. The user message holds `<untrusted_data>`, OCR, and images. Alternative: top-level Anthropic automatic caching. Rejected because the breakpoint would sit on the photos and never hit.
2. **Anthropic breakpoint.** One `cache_control: {type: ephemeral}` on the system text block. Do not set `ttl` (5 minutes is the default). Images stay in the user message after the breakpoint. A 1-hour TTL costs 2× on the write and is a poor fit for sporadic scans.
3. **OpenAI.** Split `messages` into `system` then `user`. Do not send `prompt_cache_options` while the configured models are `gpt-4o` and `gpt-4o-mini`.
4. **Gemini.** Move static text to `systemInstruction`. Leave `google_search` and `generationConfig` stable when grounding is on. Do not call `cachedContents`.
5. **Groq.** Keep the OpenAI-compatible body without `cache_control`. Ordering the static text first still helps the gpt-oss text model. The vision model `qwen/qwen3.8-27b` is not in Groq's cached-model list; no extra field will change that.
6. **OpenRouter.** Add `cache_control` on the system text only when the model id contains `anthropic` or `claude`. Other model ids stay unchanged so sticky routing can do its own implicit caching.
7. **Failure.** On HTTP 400 whose body mentions `cache_control`, retry once without it. Do not retry other 400s. Log `cache_read_input_tokens` or `usage.prompt_tokens_details.cached_tokens` with the model name. Strip `x-api-key`, `Authorization`, and `x-goog-api-key` from that log.

## Risks / Trade-offs

- [System role changes the JSON the model returns] → Temperature and the schema text stay in the prefix. Tests fixture a recorded payload and assert the normalizer still accepts it. A live call is not required in CI.
- [400 retry doubles a failure] → Only for the cache-control 400, and only once.
- [Prefix under the floor saves nothing] → Expected. Application caches in the other changes are the large saving. This change does not add tokens to chase the floor.

## Migration Plan

Backend deploy. No migration. Rollback restores the single user message. In-flight requests are stateless.

## Open Questions

None. Model floors and prices are the ones documented at planning time. Implementation should not hardcode a discount amount.
