# Tasks

## 1. Usage ledger and platform call

- [ ] 1.1 Add `PlatformVisionUsage` and the reserve/refund helper with the tier limits 10, 100, 500, 2000, and 5000. Verify a backend test that two concurrent reserves cannot exceed the Free limit by more than the in-flight reservation, and that a refund returns the unit.
- [ ] 1.2 Call platform Gemini (using `prompt_prefix.py` static instructions) from `identify_images` and `estimate_item_value_with_ai` only when no vision BYOK credential (`GEMINI`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, `OLLAMA_URL`) resolves and `PLATFORM_GEMINI_API_KEY` is set; wire appraisal metering through `ai_gate.note_platform_vision_use`, never reserve on `CERT_LOOKUP`, cache hits, or `ai_gate` skips, and skip the meter when `BILLING_ENFORCE_TIERS` is false. Verify vision and valuation tests for success decrement, 429 refund, missing key fall-through, BYOK bypass (including OpenAI/Anthropic), and zero units consumed on `CERT_LOOKUP`, `appraisal_cache`, and `ai_gate` skips.
- [ ] 1.3 Return HTTP 402 `PLATFORM_VISION_QUOTA` when the reserved call would exceed the limit, and add the usage fields to billing status. Verify the billing test for a Plus limit of 100 and the 402 body fields.

## 2. Scan hint and public copy

- [ ] 2.1 Show remaining platform scans on the web and native scan screens when the platform path will be used. Verify the scan UI test renders the remaining count and the upgrade message on 402.
- [ ] 2.2 Add the optional platform Gemini subprocessor row (preserving existing BYOK Gemini, OpenAI, Anthropic, and OpenRouter/Groq rows) and the five allowance numbers on `/pricing`. Verify the privacy and pricing tests contain `10` for Free, OpenAI, Anthropic, and the platform Gemini row, and that `.env.example` documents `PLATFORM_GEMINI_API_KEY` without a real key.

## 3. Help

- [ ] 3.1 Update `docs/USER_GUIDE.md` to say BYOK is unlimited, local/cert/cached paths are free, and the platform allowance is the no-key path. Verify the guide names the Free limit of 10 and does not tell the reader to paste the platform key into Settings.
