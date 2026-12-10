# Design

## Context

See proposal.md. `appraise_item` submits `_run_ai` in the same thread pool as certs, guides, and comps. `estimate_item_value_with_ai` always attaches up to two photos when they exist. Specs already require those deterministic sources to run, and they require AI to fill gaps the catalog does not. This design only changes when the AI call starts.

## Goals / Non-Goals

**Goals:**

- Run the existing deterministic providers to completion, then decide on AI.
- Skip the provider only when every displayed gap is already filled.
- Keep a covered raw grade off the next request.

**Non-Goals:**

- Defining the narrative rules (`derive-valuation-narrative`) or the cache tables (`cache-appraisal-and-photo-grades`).
- Changing source weights, Celery dispatch, or the public appraise URL.

## Decisions

1. **Two phases inside the existing job.** Phase 1 is the current provider pool without `_run_ai`. Phase 2 calls `estimate_item_value_with_ai` only if `coverage_gaps()` is non-empty. Alternative: leave AI in the pool and cancel it. Rejected because the HTTP call would already be in flight.
2. **Gap list is explicit.** Market is open when the only positive quotes are melt and the vault-peer median, for a coin, note, or card. Specs are open when an enrichable field is empty after static reference, cert specs, Numista, and card guides. Grade is open for a raw gradeable category unless provenance is `USER`, a slab grade exists, or a photo-grade observation matches the exact normalized bytes. Narrative is open when tier, drivers, or hold outlook is empty and the rule module does not fill it. If that module is not installed yet, empty narrative stays a gap so AI still runs.
3. **Text-only continuation.** When grade is closed and another gap is open, call the provider with metadata and no images, and ignore any grade fields in the response. Alternative: always send photos. Rejected because it spends image tokens to re-do a stored grade.
4. **Audit value.** `raw_payload["ai_status"]` is `CALLED`, `CACHE_HIT`, or `SKIPPED_COVERED`. A cache hit is the responsibility of the cache change; this change passes a preloaded AI tuple through when one is supplied and otherwise uses `CALLED` or `SKIPPED_COVERED`.
5. **Allowance.** A skip does not increment the platform vision counter. The counter does not exist until `add-managed-vision-allowance`. The call site must go through one helper so that later meter can see the skip.

## Risks / Trade-offs

- [A new spec field is forgotten in the gap list and AI never fills it] → The gap list is the enrichable field set already merged in appraisal, plus grade and the three narrative fields. A test appraises a coin with an empty designer and asserts a provider call.
- [Bullion near melt is treated as numismatic and still calls AI] → Dealer, Goldback, and fractional benchmarks count as non-melt quotes. The vault-peer median does not.
- [Phase 2 adds latency after slow guides] → Guides already dominate the wait. Skipping AI removes the longer call in the covered case.

## Migration Plan

Deploy the backend only. In-flight jobs keep the old path if the worker has not rolled. Rollback restores the parallel AI call. No data migration.

## Open Questions

None. Thresholds for narrative live in the narrative change. This gate treats an empty field as open until that change fills it.
