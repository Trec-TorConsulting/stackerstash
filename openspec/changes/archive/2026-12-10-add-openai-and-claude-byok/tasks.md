# Tasks

## 1. Backend BYOK Credentials (`apps/accounts`)

- [x] 1.1 Add `OPENAI_API_KEY` ("OpenAI API Key") and `ANTHROPIC_API_KEY` ("Anthropic Claude API Key") to `ProviderCredential.Provider` in `backend/apps/accounts/models.py` and generate the Django migration; verify with `python manage.py makemigrations --check --dry-run` and `python manage.py migrate`.
- [x] 1.2 Add unit tests in `backend/tests/test_accounts.py` verifying CRUD, encryption at rest, masking, vault-override inheritance, and audit logging for `OPENAI_API_KEY` and `ANTHROPIC_API_KEY`; verify `pytest backend/tests/test_accounts.py` passes.

## 2. Backend Vision Identification & AI Appraisal (`apps/vision` & `apps/valuation`)

- [x] 2.1 Add OpenAI (`OPENAI_CHAT_URL`, `OPENAI_VISION_MODELS`, `OPENAI_VISION_MODEL`, `OPENAI_TEXT_MODEL`) and Anthropic Claude (`ANTHROPIC_MESSAGES_URL`, `ANTHROPIC_VISION_MODELS`, `ANTHROPIC_VISION_MODEL`, `ANTHROPIC_TEXT_MODEL`) configuration constants, `_call_anthropic_messages` helper, and per-provider 429 cooldown helpers in `backend/apps/vision/services.py`; verify unit tests cover Anthropic multimodal payload formatting, text block extraction, JSON parsing, and 429 cooldown behavior.
- [x] 2.2 Wire `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` into `_attempt_ocr_fallback` (OCR text-only LLM tier) and `identify_images` (Vision AI cascade `Gemini -> OpenAI -> Claude -> Groq -> OpenRouter -> Ollama`) in `backend/apps/vision/services.py`, updating the manual fallback hint message and preserving the 48s deadline and sanitized error reporting; verify unit tests in `backend/tests/test_valuation_and_vision.py` and `backend/tests/test_branch_vision_orchestration.py` pass.
- [x] 2.3 Wire `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` into `estimate_item_value_with_ai` in `backend/apps/vision/services.py` (recording `ai_provider` as `OPENAI` or `CLAUDE`) and ensure `backend/apps/valuation/services.py` handles `OPENAI` and `CLAUDE` provenance cleanly; verify unit tests in `backend/tests/test_ai_appraisal.py` pass.

## 3. Web & Native Mobile Settings UI

- [x] 3.1 Add `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` to `PROVIDER_GROUPS`, `PROVIDER_HINTS`, and `PROVIDER_LINKS` in `frontend/src/components/settings/ByokCredentialsSection.tsx` and update `frontend/src/__tests__/settingsCoverage.test.tsx`; verify Vitest passes for settings tests.
- [x] 3.2 Add `OPENAI_API_KEY` and `ANTHROPIC_API_KEY` to `PROVIDER_NAMES` in `mobile/src/screens/settings/SettingsScreen.tsx` and update `mobile/src/__tests__/settingsScreenFull.test.tsx`; verify Jest passes for mobile settings tests.

## 4. Documentation & Final Verification

- [x] 4.1 Document OpenAI and Anthropic Claude BYOK setup and optional model override env vars in `.env.example` and `docs/USER_GUIDE.md`; verify references match the implemented provider keys and env var names.
- [x] 4.2 Run the backend, frontend, and mobile test suites for all modified modules and confirm zero regressions.
