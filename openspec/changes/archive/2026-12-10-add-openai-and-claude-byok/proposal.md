# Proposal

## Why

Stacker Stash currently supports Bring Your Own Key (BYOK) AI credentials only for Google Gemini, Groq, OpenRouter, and self-hosted Ollama. Many collectors already hold OpenAI or Anthropic (Claude) API keys and want to use them for multimodal photo identification, OCR text-only structuring, and AI-assisted item appraisals without creating additional accounts on other AI platforms.

## What Changes

- Add `OPENAI_API_KEY` (OpenAI API Key) and `ANTHROPIC_API_KEY` (Anthropic Claude API Key) to `ProviderCredential.Provider` with full `MultiFernet` encryption at rest, masked hints, audit logging, and primary-vault inheritance with per-vault overrides.
- Integrate OpenAI (Chat Completions API with multimodal vision and JSON output) and Anthropic Claude (Messages API with base64 image blocks and structured JSON output) into:
  - The OCR text-only LLM structuring tier (`_attempt_ocr_fallback`).
  - The multimodal Vision AI identification cascade (`identify_images`), respecting the existing 48s request deadline, per-provider cooldowns on HTTP 429/quota errors, and sanitized error reporting.
  - The multimodal AI appraisal pipeline (`estimate_item_value_with_ai`), including photo inspection, raw grade estimation, and inferred specs.
- Expose `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` in the **AI Vision & Search Grounding** section of Web Settings (`ByokCredentialsSection.tsx`) and Native Mobile Settings (`SettingsScreen.tsx`) with provider hints and API key portal links.
- Support environment-variable model overrides (`OPENAI_VISION_MODEL`, `OPENAI_TEXT_MODEL`, `ANTHROPIC_VISION_MODEL`, `ANTHROPIC_TEXT_MODEL`) with sensible multimodal defaults.

## Capabilities

### New Capabilities

<!-- No new standalone capabilities; this extends existing BYOK credential and Vision AI capabilities. -->

### Modified Capabilities

- `identity-tenancy`: Expand the Encrypted BYOK API key vault requirement to include `OPENAI_API_KEY` (OpenAI) and `ANTHROPIC_API_KEY` (Anthropic Claude) alongside existing AI providers.
- `vision-identification`: Extend the Multimodal Vision AI identification with fallback requirement (and OCR text-only LLM / AI appraisal fallback) to support OpenAI and Anthropic Claude BYOK providers in the identification and appraisal cascades.

## Impact

- **Backend (`apps/accounts`)**: New `ProviderCredential.Provider` choices (`OPENAI_API_KEY`, `ANTHROPIC_API_KEY`), Django migration, and credential API exposure.
- **Backend (`apps/vision`)**: New Anthropic Messages API client helper (`_call_anthropic_messages`), OpenAI Chat Completions integration reusing `_call_openai_compat_chat`, per-provider 429 cooldown helpers, and wiring into `_attempt_ocr_fallback`, `identify_images`, and `estimate_item_value_with_ai`.
- **Backend (`apps/valuation`)**: Recognize `OPENAI` and `CLAUDE` as valid `ai_provider` values in appraisal provenance/audit payloads.
- **Frontend (`frontend/src/components/settings/ByokCredentialsSection.tsx`)**: Add `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` to `PROVIDER_GROUPS`, `PROVIDER_HINTS`, and `PROVIDER_LINKS`.
- **Mobile (`mobile/src/screens/settings/SettingsScreen.tsx`)**: Add `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` to `PROVIDER_NAMES` so native mobile owners can configure and remove them.
- **Tests & Docs**: Unit tests for OpenAI/Claude vision, OCR text-only, and appraisal paths; credential CRUD tests; frontend/mobile settings tests; and updates to `docs/USER_GUIDE.md` and `.env.example`.
