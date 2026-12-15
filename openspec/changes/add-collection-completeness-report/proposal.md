# Proposal

## Why

Collectors hold partial runs across every vault category—coins, cards, Frack, paper, bullion—without a clear view of set gaps, while vault fields and melt values go stale. Registry albums are opt-in only. The product needs complete static set knowledge, a privacy-safe global learning pool that grows from BYOK contributors, automatic non-AI uplift of vault data, and a completeness report that helps finish collections.

## What Changes

- Ship a **static collection-definition corpus** covering every vault item kind the product scans and houses (coins/date-mint series, rounds and major bullion series, slabs via underlying identity, paper/Goldbacks, banknotes, trading cards, Frack/fractional metal cards), as facts-only set/slot packs.
- Add a **collection completeness report** (Reports, toggle **on by default**) that groups started collections and lists missing members from static + global learnings first.
- Add a **global shared learning cache** (set checklists + item→set membership). Rows are clean factual identity only—**no** workspace, user, photos, prices, holdings, or request provenance. BYOK AI may fill unknown sets/gaps once; the same miss MUST hit cache on the next call. Trusted learnings **auto-promote** into the static corpus after confidence/use thresholds.
- **Init ID** consults OCR → global learnings/cache → static knowledge **before** Vision AI, so non-BYOK users benefit from community learnings.
- Add a **weekly non-AI vault uplift** loop: nightly batch rotates vaults so each vault is uplifted about once per week from static + learnings only (never AI)—fill gaps, normalize near-canonical USER wording, flag photo/cost evidence gaps, refresh stale deterministic quotes. **Hourly spot → melt** while the metals market is open; uplift/enrichment batches run when the market is closed.
- BYOK AI learning runs on Reports/completeness (background later) and may retry after BYOK limits clear; it never runs inside the weekly uplift loop.
- Out of scope: auto-creating registry albums, marketplace checkout, want-list auto-population from this report (existing album path remains), scraping proprietary price guides into static tables.

## Capabilities

### New Capabilities
- `collection-completeness`: Discover started collections and report owned/missing/progress across categories using static + global learnings, with BYOK-only AI for unknown gaps and mandatory cache-on-learn.
- `vault-data-uplift`: Non-AI continuous enrichment of vault items (weekly rotation) plus hourly open-market spot/melt refresh; stale deterministic data is not left standing.

### Modified Capabilities
- `vault-reports`: Surface collection completeness when the workspace toggle is on.
- `identity-tenancy`: Persist `collection_completeness_report_enabled` (default on).
- `static-reference-completeness`: Treat collection/set definition packs as a CORE coverage domain; accept auto-promoted learnings that meet trust thresholds.
- `server-reference-cache`: Host the deployment-wide privacy-safe learning cache (set + item→set keys) shared across all vaults.
- `vision-identification`: Init ID cascade MUST try non-AI methods (OCR, global learnings/cache, static) before Vision AI.

## Impact

- Backend: collection packs + learning cache + promote path; completeness engine on reports; BYOK-gated learning calls; Celery nightly uplift rotator and hourly spot/melt when market open; Init ID cascade wiring.
- Frontend/mobile: Reports completeness section; Settings toggle; honest “catalog incomplete / unknown gaps” empty states.
- Non-BYOK users read shared learnings; only BYOK workspaces may write new AI-derived global facts.
