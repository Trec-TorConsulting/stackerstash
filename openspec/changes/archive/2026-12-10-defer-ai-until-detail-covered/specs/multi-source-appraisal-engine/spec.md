# Spec Delta

## MODIFIED Requirements

### Requirement: Non-short-circuiting multi-source appraisal
The system SHALL dispatch `AppraisalJob` and CSV batch appraisal execution exclusively to hardened Celery tasks (never spawning in-process `threading.Thread(..., daemon=True)` workers), remove `?sync=true` from the public `POST /items/{item_id}/appraise` endpoint, enforce per-workspace rate limits and active-job concurrency caps, validate/URL-encode `cert_number` in PCGS/PSA calls, redact query-string API keys from `httpx` exception logs, and enforce `require_editor(request)` on `POST /spots/refresh`. Deterministic sources (melt, certs, guides, card prices, and comps) SHALL all run. The multimodal AI provider call SHALL wait until those sources finish and SHALL run only when the detail-coverage checklist is still open.

#### Scenario: Appraisal requests dispatch to Celery without sync DoS or daemon threads
- **WHEN** an editor triggers `POST /items/{item_id}/appraise` or imports a CSV batch
- **THEN** the endpoint creates an `AppraisalJob` atomically and enqueues a Celery task without spawning a daemon thread or honoring `?sync=true` in production

#### Scenario: Viewer cannot trigger spot price refresh
- **WHEN** a workspace `VIEWER` calls `POST /spots/refresh`
- **THEN** `require_editor(request)` rejects the request with HTTP 403

#### Scenario: Bullion-weighted numismatic coin without BYOK price guides
- **WHEN** an appraisal runs for a silver coin with non-zero melt value and no PCGS or Greysheet credentials configured
- **THEN** the system computes the live melt floor, runs realized comp lookup, and calls multimodal AI if those results leave a detail gap, rather than terminating at `SPOT_MELT`

#### Scenario: Certified PCGS coin with melt value
- **WHEN** an appraisal runs for a PCGS-certified coin with a valid cert number and PCGS token
- **THEN** the system records both the live melt value and the PCGS price guide value, and preserves any additional comp or AI context in the appraisal payload

## ADDED Requirements

### Requirement: AI appraisal runs only for uncovered details
The system SHALL call the multimodal AI provider only when a detail gap remains after deterministic sources. A gap is an empty enrichable spec field, a raw grade that is neither user-locked nor covered by an exact photo observation, a missing narrative field, or the lack of a non-melt market quote. Melt alone SHALL NOT close the market gap for a coin, note, or card.

#### Scenario: Fully covered slab is not sent to AI
- **WHEN** appraisal of a certified coin already has a price-guide quote, filled specs, a certified grade, and narrative fields
- **THEN** the system makes no AI provider request, leaves those fields unchanged, and records `SKIPPED_COVERED` in the valuation audit

#### Scenario: Numismatic coin with only melt still calls AI
- **WHEN** appraisal of a coin has a melt value, no guide or comp quote, and empty specs
- **THEN** the system calls the AI provider and does not finish on melt alone

#### Scenario: Vault peer median does not close the market gap
- **WHEN** the only non-melt figure is a median of other items in the same vault
- **THEN** the market gap stays open and AI is still eligible

#### Scenario: Covered grade forces a text-only AI call
- **WHEN** a raw grade is user-locked or already stored for the current exact photo bytes, and a market or spec gap remains
- **THEN** the AI request omits the photos and does not replace the stored grade

#### Scenario: Bullion with a dealer quote and full specs skips AI
- **WHEN** a cataloged round has fine weight, a dealer or exchange benchmark, no empty enrichable spec, no raw-grade gap, and narrative fields
- **THEN** the system records `SKIPPED_COVERED` and does not call the AI provider

#### Scenario: Skipped AI performs no provider call
- **WHEN** the checklist is covered
- **THEN** the appraisal completes with no outbound AI HTTP request and does not count a platform vision unit
