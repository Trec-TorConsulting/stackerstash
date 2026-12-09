# Design

## Context

See `proposal.md` for motivation and scope. Stacker Stash already has:
- An encrypted BYOK credential store (`ProviderCredential` in `backend/apps/accounts/models.py`) using `MultiFernet`, masked hints, audit logging, and vault-override → owner-default inheritance (`resolve_workspace_secret`).
- A local-first Vision AI identification pipeline (`identify_images` and `_attempt_ocr_fallback` in `backend/apps/vision/services.py`) and multimodal AI appraisal (`estimate_item_value_with_ai`), which currently cascade across `GEMINI → GROQ → OPENROUTER → OLLAMA`.
- A reusable `_call_openai_compat_chat` helper in `backend/apps/vision/services.py` that already formats OpenAI-compatible Chat Completions requests with base64 `image_url` payloads and parses JSON responses.
- Dynamic BYOK Settings UIs on both Web (`frontend/src/components/settings/ByokCredentialsSection.tsx`) and Native Mobile (`mobile/src/screens/settings/SettingsScreen.tsx`) driven by `GET /api/v1/settings/credentials`.

## Goals / Non-Goals

**Goals:**
- Add `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` as first-class BYOK credentials with zero plaintext exposure and full vault inheritance.
- Integrate OpenAI and Anthropic Claude into all three AI execution paths: OCR text-only structuring, compact Vision AI identification, and multimodal AI appraisal.
- Preserve the 48s identification deadline, 40s appraisal deadline, per-provider 429 cooldowns, and sanitized error messages.
- Expose both providers in Web and Mobile Settings with clear hints and API key portal links.

**Non-Goals:**
- Adding a per-workspace "preferred AI provider" ordering selector UI (the deterministic cascade order `Gemini → OpenAI → Claude → Groq → OpenRouter → Ollama` is used; users who only configure OpenAI or Claude automatically route directly to their configured provider).
- Adding server-side/platform-funded OpenAI or Claude keys (this is strictly BYOK per workspace).
- Replacing or modifying Ollama SSRF protections or image EXIF stripping.

## Decisions

### 1. Provider enum keys and labels
- Add `OPENAI_API_KEY = "OPENAI_API_KEY", "OpenAI API Key"` and `ANTHROPIC_API_KEY = "ANTHROPIC_API_KEY", "Anthropic Claude API Key"` to `ProviderCredential.Provider`.
- **Rationale**: Matches the existing `GROQ_API_KEY` / `OPENROUTER_API_KEY` naming convention, fits within `max_length=32`, and requires only a standard Django `AlterField` migration.
- **Alternative considered**: Naming them `OPENAI` / `CLAUDE` (like `GEMINI`). Using `*_API_KEY` is more explicit and consistent with all newer BYOK keys in `ProviderCredential.Provider`.

### 2. Cascade ordering: `Gemini → OpenAI → Claude → Groq → OpenRouter → Ollama`
- Place OpenAI and Anthropic Claude immediately after Gemini and before the free-tier/aggregator fallbacks (Groq, OpenRouter) and local Ollama.
- **Rationale**: Users who explicitly configure paid BYOK keys for OpenAI or Claude expect high-accuracy multimodal models to run ahead of free-tier fallbacks when Gemini is absent or rate-limited. Users who only configure OpenAI or only Claude will hit their chosen provider first with zero extra latency.

### 3. OpenAI API integration
- Reuse `_call_openai_compat_chat` against `https://api.openai.com/v1/chat/completions` with `Authorization: Bearer <key>`.
- Default models (overridable via env vars):
  - `OPENAI_VISION_MODELS = ("gpt-4o-mini", "gpt-4o")` (env `OPENAI_VISION_MODEL`, default `gpt-4o-mini` for fast, low-cost vision identification and appraisal).
  - `OPENAI_TEXT_MODEL` (env, default `gpt-4o-mini`) for OCR text-only structuring.
- **Rationale**: Zero new SDK dependencies (uses existing `httpx`), reuses battle-tested JSON extraction and timeout handling.

### 4. Anthropic Claude Messages API integration
- Add `_call_anthropic_messages(api_key, model, prompt, images=None, max_tokens=1024, timeout=25.0)` in `backend/apps/vision/services.py` calling `https://api.anthropic.com/v1/messages` with headers:
  - `x-api-key: <api_key>`
  - `anthropic-version: 2023-06-01`
  - `content-type: application/json`
- Format multimodal content blocks as Anthropic image blocks (`{"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}}`) followed by `{"type": "text", "text": prompt}`.
- Default models (overridable via env vars):
  - `ANTHROPIC_VISION_MODELS = ("claude-sonnet-4-20250514", "claude-3-5-haiku-latest")` (env `ANTHROPIC_VISION_MODEL`, default `claude-sonnet-4-20250514`).
  - `ANTHROPIC_TEXT_MODEL` (env, default `claude-3-5-haiku-latest`) for OCR text-only structuring.
- Extract text from `data["content"]` blocks where `block.get("type") == "text"` and parse with existing `_extract_json_block`.
- **Rationale**: Avoids adding the `anthropic` Python SDK dependency while keeping full control over `httpx` timeouts, headers, and error sanitization.

### 5. Per-provider 429 cooldowns
- Generalize `_is_gemini_in_cooldown` / `_mark_gemini_cooldown` (or add sibling helpers for `openai` and `claude`) using the existing Django Redis cache with a 120s TTL so repeated 429s fail fast to the next provider without wasting request budget.

### 6. Frontend and Mobile Settings UI
- Web (`ByokCredentialsSection.tsx`): Add `"OPENAI_API_KEY"` and `"ANTHROPIC_API_KEY"` to the `"AI Vision & Search Grounding"` group right after `"GEMINI"`, with hints and links (`https://platform.openai.com/api-keys` and `https://console.anthropic.com/settings/keys`).
- Mobile (`SettingsScreen.tsx`): Add `"OPENAI_API_KEY"` and `"ANTHROPIC_API_KEY"` to `PROVIDER_NAMES` so native mobile owners see them automatically in the BYOK settings list.

## Risks / Trade-offs

- [Model deprecation over time] → Make all default model names overridable via environment variables (`OPENAI_VISION_MODEL`, `OPENAI_TEXT_MODEL`, `ANTHROPIC_VISION_MODEL`, `ANTHROPIC_TEXT_MODEL`) and support a fallback tuple of models per provider.
- [Anthropic does not have a strict `response_format: json_object` parameter] → Prompt already instructs "Return ONLY valid JSON", and `_extract_json_block` already strips markdown fences and extracts the outermost JSON object cleanly.
- [Total cascade latency if a user configures many providers and several fail] → Enforce the existing `deadline - time.monotonic() >= 5.0` guard before each provider attempt so the 48s identification deadline and 40s appraisal deadline are never breached.
