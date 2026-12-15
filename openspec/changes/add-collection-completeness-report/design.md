# Design

## Context

See proposal.md for motivation. Today: `build_vault_reports` has no set-gap section; registry templates cover a few albums; static reference and card checklists exist but are not a complete cross-category collection corpus; Init ID is local-first but does not yet consult a global set-learning pool; spot refresh and stale re-appraise exist but are not framed as a weekly non-AI vault uplift rotator. Workspace prefs already use booleans like `auto_sort_enabled`.

## Goals / Non-Goals

**Goals:**
- Static-first collection packs for all vault categories + global privacy-safe learnings.
- Completeness report (default-on toggle) using static/cache first; BYOK AI only for unknowns; cache so the same miss never pays twice.
- Init ID: OCR → learnings/cache → static → Vision AI last; non-BYOK reads shared pool.
- Weekly non-AI uplift (closed market / nights) rotating all vaults; hourly spot→melt while market open; stale deterministic data refreshed properly.
- Auto-promote trusted learnings into static packs.

**Non-Goals:**
- AI inside the weekly uplift loop.
- Platform (non-BYOK) AI for set learning.
- Storing vault/user/photos/prices in the learning cache.
- Auto-creating registry albums or want-list rows from the report.
- Bulk proprietary price-guide tables in static corpus.

## Decisions

### 1. Two paths: learning vs uplift
- **Choice:** Keep BYOK learning (Reports/completeness; background later; retry when BYOK quota clears) separate from weekly uplift (never AI).
- **Why:** Community growth without burning AI on routine enrichment; non-BYOK still benefits from the pool.
- **Alternatives:** Single AI-heavy enrichment job — rejected (cost, privacy, contradicts “loops must not use AI”).

### 2. Global learning cache shape
- **Choice:** Deployment-wide tables/rows keyed by (a) canonical set key → checklist slots, (b) item fingerprint → set key(s). Fields: factual slots/criteria, confidence, `source_name`, timestamps only.
- **Why:** Fastest dual-key hit; mirrors shared cert-identity cache privacy pattern.
- **Alternatives:** Workspace-only cache — rejected (no community leverage).

### 3. Collection packs as CORE static domain
- **Choice:** Author/seed packs per category (coins date/mint series, bullion collectible series, paper/Goldback, banknotes, TCG/sports checklists, Frack series); reuse registry template slots where they already exist; mark coverage tier per pack.
- **Why:** Report quality depends on complete knowledge, not ad-hoc titles.
- **Alternatives:** Templates-only — too sparse for cards/Frack.

### 4. Promote threshold
- **Choice:** After N successful cache hits (or explicit confidence floor + validation), upsert into static collection packs with learning provenance (not vault ids). Invalid/failed AI never promotes.
- **Why:** Decision 2B — corpus grows from trusted reuse.
- **Alternatives:** Manual-only promote — slower growth.

### 5. Completeness on `valuation/reports`
- **Choice:** Extend `build_vault_reports` with `collection_completeness`, gated by `collection_completeness_report_enabled` (default True).
- **Why:** One Reports fetch; viewers included.
- **Alternatives:** Separate endpoint — extra client complexity.

### 6. BYOK gate for learning writes
- **Choice:** Only workspaces with usable vision BYOK may invoke learning AI; writes go global. Reads are universal.
- **Why:** User decision 4B; aligns contribution with who pays the key.
- **Alternatives:** Platform-metered learning — rejected.

### 7. Weekly uplift + hourly spot
- **Choice:** Celery: (a) hourly spot refresh + melt recompute while market open; (b) closed-market nightly job selecting `ceil(active_vaults/7)` workspaces (stable hash/rotation cursor) for non-AI uplift (identity/specs/set membership, near-canonical USER normalize, evidence/cost flags, deterministic stale quote refresh).
- **Why:** Matches M1/M2 and weekly coverage without slamming all vaults nightly.
- **Market calendar:** Use a simple metals-market open window (e.g. configured UTC hours / weekday rules); document in ops config.
- **Alternatives:** Uplift every vault nightly — heavier; spot only on uplift — leaves intraday melt stale.

### 8. Near-match USER normalization
- **Choice:** Normalize USER titles/identity strings when fingerprint matches and similarity ≥ threshold (e.g. token/Levenshtein); never overwrite USER-locked market price or certified grade fields.
- **Why:** Uniformity without destroying intentional locks.
- **Alternatives:** Never touch USER — leaves inconsistent titles forever.

### 9. Init ID cascade insertion
- **Choice:** After OCR/cert local steps, query global learnings + static packs before text-LLM/Vision.
- **Why:** E + community pool for non-BYOK.
- **Alternatives:** Vision-first — burns tokens and ignores shared knowledge.

### 10. Stale policy
- **Choice:** Define staleness TTLs for melt (tied to spot age) and deterministic market quotes; uplift and open-market jobs refresh via non-AI methods; multimodal AI appraisal remains on existing user/job paths, not uplift.
- **Why:** “Stale data is not allowed” without pulling AI into the loop.

## Risks / Trade-offs

- **[Risk] Bad AI learning poisons the global pool** → Mitigation: confidence floor, validation against schema/slot shape, promote only after reuse, operator discard, never store vault PII.
- **[Risk] Pack authoring is large** → Mitigation: prioritize CORE series/sets shipped by identify today; mark others catalog-limited; grow via promote.
- **[Risk] Near-match overwrites intentional quirky titles** → Mitigation: high similarity threshold; skip when USER lock flag set on title if introduced; audit log.
- **[Risk] Nightly uplift load** → Mitigation: slice by week; per-vault item batching; skip recently uplifted.
- **[Risk] Market open/closed heuristics wrong for some metals** → Mitigation: configurable window; melt still correct relative to last spot.

## Migration Plan

1. Migrations: workspace toggle; learning cache tables; optional uplift cursor/last_uplifted_at.
2. Seed/expand collection packs (phased CORE).
3. Wire Init ID + completeness read paths to cache/static.
4. Enable BYOK learning write + promote job.
5. Enable hourly spot/melt and weekly uplift rotator.
6. Ship Reports UI + Settings toggle.
7. Rollback: disable jobs via flags; toggle defaults remain safe; cache tables can stay read-only.

## Open Questions

- Exact promote thresholds (N hits / confidence) — tune in implementation with sane defaults (e.g. confidence ≥ 0.85 and ≥ 3 distinct-vault hits) without changing behavior contracts.
- Optional later: “Create album from this collection” deep link — not required for acceptance.
