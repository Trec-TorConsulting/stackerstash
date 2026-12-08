# Design

## Context

See proposal.md for motivation. Today `StaticNumismaticSpec` / `StaticBanknoteSpec` / `StaticCardSpec` already model the right fields (`mintage`, `is_key_date`, `item_kind=VARIETY`, Friedberg/Pick, star runs, card set indexes), and `server-reference-cache` already requires broad coverage—but fixtures are demo-scale and `match_static_reference` still leans on a small in-code `STATIC_REFERENCE_CATALOG` for bullion types. Completeness is a data + sync + match-payload problem, not a greenfield schema.

Companion OpenSpec change handles writing match/enrichment facts onto `CollectionItem` for user access; this design stops at making the corpus complete and matchable.

## Goals / Non-Goals

**Goals:**
- Ship a curated, attributable factual corpus at date/mint (and variety) granularity for CORE domains
- Keep match APIs returning full factual payloads (mintage, key-date, variety candidates, physical specs)
- Make seed/sync and coverage reporting scale to thousands of rows
- Preserve existing Redis/DB cache invalidation patterns

**Non-Goals:**
- Recreating Red Book / Greysheet / CDN price guides
- Scraping copyrighted guidebook prose or proprietary price columns
- Changing item persistence / ItemOut / scan save paths (separate change)
- Guaranteeing 100% world-coin or every obscure VAM; CORE + EXTENDED tiers define “complete for Stacker Stash”

## Decisions

### 1. Expand fixtures + bulk upsert; keep existing models
**Choice:** Keep `StaticNumismaticSpec` (and siblings); split large corpora into versioned fixture packs under `backend/apps/catalog/fixtures/reference/` (e.g. `us_lincoln_cents.json`, `us_morgan_dollars.json`, `varieties_major.json`, `us_star_runs.json`) loaded by `reference_sync` / management command.
**Why:** Models already have the columns; rewriting schema would churn without benefit.
**Alternatives:** New normalized `DateMintMintage` table — deferred unless query performance forces it; JSON packs mapped into current rows are enough for v1.

### 2. Date/mint rows vs type rows
**Choice:** CORE US series stored as one row per year+mint (and type variants when mintage differs); type-level bullion rows remain for products with stable specs across years, with year rows only when mintage/security design changes matter (e.g. ASE Type 1 vs Type 2).
**Why:** Matches how collectors ID coins and how mintage/key-date work; avoids exploding bullion into redundant year clones.

### 3. Varieties as `item_kind=VARIETY` linked via `extra_specs`
**Choice:** Store major varieties/errors as `VARIETY` rows with `extra_specs.parent_ref_key` (or year/mint/series keys) and catalog ids in `catalog_numbers` / dedicated fields in `extra_specs` (`vam`, `fs`, `coneca`, `error_type`, `diagnostics`).
**Why:** Already supported by model `ItemKind.VARIETY`; avoids premature schema churn. Match layer unions parent date/mint + child variety candidates into the payload.

### 4. Licensed-safe source policy
**Choice:** Curate from US Mint / BEP published figures, public mintage compilations we have rights to redistribute, government/numismatic open data, and hand-maintained Stacker Stash packs with `source_name` on every row. No Red Book OCR, no Greysheet dumps.
**Why:** One-stop factual ID without copyright landmines. Price remains live/BYOK/comps.

### 5. Coverage gates in sync status
**Choice:** Add domain coverage thresholds (configurable constants) exposed on sync-status: e.g. CORE US series must exceed demo seed counts; varieties domain must be non-empty for famous-error checklist.
**Why:** Makes “complete” testable instead of aspirational.

### 6. Match layer reads DB first at scale
**Choice:** Ensure `match_static_reference` queries DB with series/year/mint indexes (not “first 200 rows”), merges in-code bullion constants only as fallback for weight/purity presets, and always returns `specs` + `varieties` + `is_key_date` in the match dict.
**Why:** Existing bug/limit (search beyond 200) already noted in numismatic-specs-enrichment; completeness fails if match cannot see the corpus.

## Risks / Trade-offs

- **[Risk] Large fixture PRs / repo size** → Mitigation: split packs, optional compressed artifacts, generate from build scripts committed separately if needed; keep CORE packs in-repo for tests.
- **[Risk] Mintage figure disputes / revisions** → Mitigation: `source_name` + `last_synced_at`; prefer mint-published; allow fixture overrides with audit in sync log.
- **[Risk] Variety catalog scope creep (every VAM)** → Mitigation: EXTENDED tier = major/collectible varieties and famous errors only; document exclusion of exhaustive VAM encyclopedia.
- **[Risk] Match latency with large tables** → Mitigation: existing indexes on series/country/denomination; add year + mint mark query helpers; keep versioned match cache.
- **[Risk] Confusion with companion persistence change** → Mitigation: this change does not write to `CollectionItem`; document dependency order in tasks.

## Migration Plan

1. Land fixture packs + loader behind existing sync commands (dev SQLite + prod Postgres).
2. Run seed/sync in staging; verify coverage status domains flip to complete.
3. Ship match payload tests for key dates and famous errors.
4. Rollback: revert fixture packs / re-seed prior fixtures; DB upsert is additive by `ref_key`—prior keys remain if new packs removed and re-seeded from old files.

## Open Questions

- Exact CORE world-coin list beyond sovereign bullion (e.g. how deep for Canadian/UK circulating) can be finalized during fixture curation without changing requirements.
- Whether sports-card set indexes use the same `StaticCardSpec` rows or a thinner index-only `ref_key` convention—implementation detail if ItemKind/card_game remains queryable.
