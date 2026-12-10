# Proposal

## Why

CoinSnap-style collectors expect the camera to identify a coin before they create a Google, OpenAI, or Anthropic key. Bring-your-own-key remains the right power-user path, and it is a wall for the first session. A metered platform allowance lets Free and paid tiers try vision immediately, while BYOK stays unlimited and unmetered and local-first / cached / cert-resolved paths stay free.

## What Changes

- When the active vault has no usable vision BYOK credential, identification and AI appraisal may call a platform Gemini key (`PLATFORM_GEMINI_API_KEY`) held only on the server, using the existing static-prefix prompt formatting (`prompt_prefix.py`).
- Successful platform calls consume a monthly allowance: Free 10, Plus 100, Unlimited 500, Dealer Pro 2000, Dedicated 5000. The counter is UTC calendar month, per account owner, and covers identification and platform AI appraisal as one unit each.
- Any saved BYOK vision credential (`GEMINI`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or `OLLAMA_URL`) bypasses the platform path and does not consume the allowance.
- Calls that avoid an AI provider request—local OCR, `CERT_LOOKUP`, perceptual / `PublicCertIdentity` cache hits, `ai_gate` skipped appraisals (`note_platform_vision_use(skipped=True)`), and `appraisal-result-cache` hits (7-day workspace market cache or 90-day exact photo-grade cache)—do not consume a unit.
- Exhausted allowance returns HTTP 402 `PLATFORM_VISION_QUOTA` with usage and reset time. Local OCR, cert lookup, manual entry, and already-saved items keep working.
- Missing platform key fails closed to today's non-platform behavior. It does not pretend the scan succeeded.
- `BILLING_ENFORCE_TIERS=false` disables the meter for self-hosters.
- Privacy copy gains an optional platform-Gemini subprocessor, separate from user BYOK (which already lists Gemini, OpenAI, Anthropic, and OpenRouter/Groq).

Assumptions: the platform provider is Gemini, matching the existing primary vision client. Quotas above are the launch numbers. Failed provider responses and user-aborted calls do not consume a unit.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `vision-identification`: Platform Gemini fallback and quota behavior on identify and AI appraisal.
- `tiered-access-and-billing`: Monthly platform vision allowance by tier.
- `public-marketing-website`: Optional platform Gemini disclosed in the subprocessor table and pricing.

## Impact

- `backend/apps/vision/services.py`, `backend/apps/valuation/ai_gate.py` (`note_platform_vision_use`), `backend/apps/valuation/services.py`, a usage ledger model, billing status payload, scan UI quota hint.
- Server secret `PLATFORM_GEMINI_API_KEY` in the cluster secret, never in git and never returned by the API.
- Does not change the BYOK encryption requirements.
