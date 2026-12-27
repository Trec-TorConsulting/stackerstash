# Design

## Context

`CollectionItem` already stores `variety`, `vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, and `error_type`, but none carry DB indexes, `sheldon_number` and `coneca_number` do not exist, and `list_items` cannot filter, sort, or search by attribution codes. Meanwhile, the archived `coin-spotter-guide` engine renders text-only spot checks on Web Scan & Add without persisting triage findings, embeds `estimated_raw_value_range_usd` from `Inputs/` Part 4 into static chunks, omits 19 of 36 `us_spot_` rows from `varieties_errors`, and leaves Mobile without variety/error inputs, filters, or spot-check UX.

## Goals / Non-Goals

**Goals:**
- Store every confirmed variety/error attribution and PMD triage finding in dedicated indexed columns directly on `CollectionItem` for sub-50ms workspace-scoped filtering, sorting, and search across 10k+ items.
- Provide clean-room schematic SVG die-marker overlays (zero copyrighted photography) with zoom-loupe inspection on the user's captured obverse/reverse photos.
- Provide an offline-capable, deterministic PMD vs. Mint Error triage decision tree that maps answers directly to `attribution_status`, `error_classification`, and `pmd_type`.
- Eliminate data bugs (`"1878.0"` years, missing 19 `us_spot_` rows, `Buffalo` cross-series false match, leaked static USD price ranges) and achieve Web + Mobile parity.

**Non-Goals:**
- Bundling copyrighted Cherrypickers' Guide, VAMWorld, or Variety Vista photography or prose.
- Embedding static retail/auction USD price ranges in the reference corpus (valuations belong in dynamic pricing/appraisal flows).
- Automated computer-vision die-marker detection (overlays guide human verification).

## Decisions

### 1. Per-Item Indexed Columns on `CollectionItem`
Add five new columns directly on `CollectionItem`:
- `sheldon_number` (`CharField(32)`, default `""`) — Early Large Cents (`S-1`..`S-295`, `NC-*`).
- `coneca_number` (`CharField(32)`, default `""`) — CONECA master listings (`DDO-001`, `DDR-002`, `RPM-004`, `OMM-001`).
- `attribution_status` (`CharField(16)`, choices: `UNCHECKED`, `CONFIRMED`, `PMD_RULED_OUT`, `NEEDS_REVIEW`, default `UNCHECKED`).
- `error_classification` (`CharField(24)`, choices: `NONE`, `DIE_VARIETY`, `PLANCHET_ERROR`, `STRIKING_ERROR`, `DIE_ERROR`, `PMD`, default `NONE`).
- `pmd_type` (`CharField(32)`, choices: `NONE`, `MACHINE_DOUBLING`, `DRYER_COIN`, `VISE_JOB`, `PLATING_BLISTER`, `DIE_DETERIORATION`, `ACID_CORROSION`, `SPOONED_EDGE`, `POST_MINT_PLATED`, `ALTERED_DATE_MINTMARK`, `OTHER_PMD`, default `NONE`).

Add composite B-tree indexes scoped by `workspace` (matching Postgres multi-tenant query plans and portable to Drizzle `index()` definitions):
- `(workspace, fs_number)`, `(workspace, vam_number)`, `(workspace, overton_number)`, `(workspace, sheldon_number)`, `(workspace, coneca_number)`, `(workspace, breen_number)`, `(workspace, snow_number)`, `(workspace, error_classification)`, `(workspace, attribution_status)`.

**Alternative considered:** Separate `ItemAttribution` 1:1 table. Rejected because single-table columns avoid polymorphic JOINs during 10k-item vault browsing, CSV streaming exports, and multi-column sorting.

### 2. Canonical Attribution Code Normalizer
Create a pure deterministic normalizer `normalize_attribution_code(catalog, raw)` shared conceptually between Python backend and TS clients:
- Trim, uppercase, collapse spaces/unicode dashes, strip leading `#`, ensure canonical prefixes (`FS-101`, `VAM-14`, `VAM-1A`, `O-101`, `S-262`, `DDO-001`, `B-1234`, `S1-1`).
- Reject strings longer than 32 chars or containing invalid control characters; persist raw unparsed shorthand only in `variety` or `notes`.
- Protect `USER`-authored codes via `specs_provenance` (`"USER"` never overwritten by static hydration or AI).

### 3. Clean-Room Schematic SVG Die-Marker Overlays
Define a compact (<50 KB total gzipped) JSON schema of clean-room schematic zone definitions keyed by `series` / `ref_key` / `variety_key`:
- Coordinate system: normalized circle `[0..100, 0..100]`, side (`OBVERSE` | `REVERSE`), zone shape (`circle` | `arc` | `rect` | `polygon`), clock-face hint (e.g., `"2 o'clock"`), short original diagnostic cue (e.g., `"Raised rounded separation on outer rim letters"`).
- Rendered as an inline SVG schematic next to an interactive pinch/wheel zoom loupe over the user's own photo. No copyrighted photos are bundled or scraped.

### 4. Interactive PMD vs. Mint Error Triage Decision Tree
Model the triage tree as declarative static JSON (`nodes[]` with `id`, `question`, `clues[]`, `options[{label, next_node_id | outcome}]`):
- Rooted in Error-Ref.com public conceptual taxonomy (Planchet, Striking, Die Errors vs. PMD).
- Terminal outcome nodes map deterministically to `{ error_classification, pmd_type, attribution_status, beginner_summary, next_action }`.
- Runs 100% offline on Web and Mobile; confirming an outcome patches the item's indexed fields (or prefills `ScanDetailsForm` / `ScanReviewScreen` prior to save) and records `specs_provenance` = `"USER"`.

### 5. Corpus Hygiene & Facts-Only Enforcement
- Strip `Estimated_Raw_Value_Range_USD` / `estimated_raw_value_range_usd` from `varieties_errors`, fixture packs, and `spot_checks.py` responses; retain `rarity_tier` and `key_tier` (facts/classifications, not price guides).
- Include all 19 missing `us_spot_` varieties (1944-P/D/S steel, 1969-S DDO, 1982-D Small Date copper, 1983 DDR, 1995 DDO, 1943-P 3/2, 1949-D/S, 1954-S/D, 1971 No S Proof, 1968/1970/1975/1983 No S Proof dimes, 1999-P Delaware Spitting Horse, 1966/1972-D No FG & 1974-D DDO Kennedys) in the compiled `varieties_errors` table.
- Parse Excel float year strings (`"1878.0"` -> `1878`) strictly as integers.
- Seed clean-room starter sets of Overton (`O-*` Capped Bust Half Dollars) and Sheldon (`S-*` Early Large Cents) key attribution codes.
- Fix `_series_matches()` in `spot_checks.py` to require full series token boundaries so `"Buffalo Nickel"` never cross-matches `"Gold Buffalo"`.

## Risks / Trade-offs

- **Index write overhead on `CollectionItem`:** Adding 9 composite B-tree indexes slightly increases insert cost. Mitigation: all indexes are narrow (`VARCHAR(16..32)` + `UUID workspace_id`) and target high-selectivity reads; consider partial indexes (`WHERE fs_number <> ''`) on Postgres to keep index footprints tiny.
- **Partial code ambiguity (`1955 DDO` vs `FS-101`):** Mitigation: store canonical code in `fs_number` (`FS-101`), error type in `error_classification` (`DIE_VARIETY`), and human label in `variety` (`Doubled Die Obverse`).
- **Schema parity with `vercel-step1..5`:** Define explicit Drizzle/Postgres column names and enum constants in documentation so the TypeScript API mirrors Django 1:1.
