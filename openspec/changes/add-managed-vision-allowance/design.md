# Design

## Context

See proposal.md. Vision identification already cascades BYOK `Gemini -> OpenAI -> Claude -> Groq -> OpenRouter -> Ollama` inside `backend/apps/vision/services.py` within the 35-second identify budget, with `CERT_LOOKUP` before any LLM, `PublicCertIdentity` sharing, perceptual caching, and byte-stable static instruction prefixes (`backend/apps/vision/prompt_prefix.py`). Appraisals already run guides, comps, static reference, and melt first, skip AI via `backend/apps/valuation/ai_gate.py` (which exposes `note_platform_vision_use(*, skipped: bool)` as the single meter call site), and reuse cached AI payloads via `backend/apps/valuation/appraisal_cache.py`. Billing tiers and HTTP 402 `PLAN_LIMIT_REACHED` already exist.

## Goals / Non-Goals

**Goals:**

- Call platform Gemini only when no vision BYOK credential resolves, local/cert/cache/gate paths did not already satisfy the request, and the owner has remaining monthly units.
- Wire appraisal metering through `ai_gate.note_platform_vision_use` and reuse `prompt_prefix.py` static instructions so Gemini 2.5 implicit prefix caching applies.
- Expose the allowance on billing status and in the scan UI.
- Disclose platform Gemini on the public privacy and pricing pages without disturbing existing BYOK rows (Gemini, OpenAI, Anthropic, OpenRouter/Groq).

**Non-Goals:**

- Platform keys for pricing providers (PCGS, Greysheet, eBay).
- Letting the user pick the platform model.
- Metering local OCR, `CERT_LOOKUP`, `ai_gate`-skipped appraisals, or cache hits.

## Decisions

1. **One ledger row per owner per UTC month.** `PlatformVisionUsage(user, period, used)` with `period` as `YYYY-MM`. Reserve one unit inside `transaction.atomic` with `select_for_update` only right before an actual platform Gemini HTTP call (never before `CERT_LOOKUP`, perceptual cache, `appraisal_cache`, or `ai_gate`), then refund the unit inside a locked transaction if the provider call fails, returns HTTP 429, times out, or fails to parse. That honors "errors and skipped calls do not consume" while bounding concurrent overshoot.
2. **Platform key never joins the BYOK cascade order.** If any vision BYOK key (`GEMINI`, `OPENAI_API_KEY`, `ANTHROPIC_API_KEY`, `GROQ_API_KEY`, `OPENROUTER_API_KEY`, or `OLLAMA_URL`) resolves on the vault or default vault, the existing cascade runs and the platform key is not used. If none resolve and an AI call is still needed, one Gemini call uses `PLATFORM_GEMINI_API_KEY`, `PLATFORM_GEMINI_MODEL` (defaulting to the existing Gemini model constant), and the static instruction prefix from `prompt_prefix.py`.
3. **Single appraisal meter hook.** `backend/apps/valuation/ai_gate.py` already defines `note_platform_vision_use(*, skipped: bool)`. When an appraisal is skipped by the coverage gate or served from `appraisal_cache`, `note_platform_vision_use(skipped=True)` returns `False` and no unit is reserved.
4. **Quota table is code, not Stripe metadata.** Constants next to the plan catalog: 10, 100, 500, 2000, 5000. `BILLING_ENFORCE_TIERS=false` skips reserve and refund.
5. **Scan UI reads billing status.** When `platform_vision_limit` is non-null and no vision BYOK key is configured, Scan shows "n platform scans left this month". A 402 uses the existing upgrade toast pattern with the reset date.

## Risks / Trade-offs

- [Platform bill runs away] → Monthly caps plus `ai_gate` / `appraisal_cache` / `CERT_LOOKUP` / Gemini 2.5 implicit prefix caching keep actual model calls low. The key is server-side. Logs record provider name `PLATFORM_GEMINI` and the user id, not the key.
- [Refund races] → Both reserve and refund lock the usage row. A process crash between reserve and refund leaks at most one unit; document that in the code comment next to reserve.

## Migration Plan

New table. No backfill. The feature stays dark until `PLATFORM_GEMINI_API_KEY` is set, which matches the fail-closed requirement. Rollback stops sending the key; reserved units become irrelevant.

## Open Questions

None. The quota numbers are the launch contract in the spec.
