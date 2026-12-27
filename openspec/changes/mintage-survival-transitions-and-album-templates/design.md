# Design

## Context

`apps/registry` and `apps/catalog/collection_completeness.py` maintain separate set definitions, while `collector_sets.json` contains a third disconnected list of 44 templates (8–9 corrupted by unquoted commas in `series_scope`). Survival counts sit only inside `compiled/chunks/key_dates.json`, live cert population sits unindexed inside `CollectionItem.attributes` JSON, and transitional-year logic contains factual bugs (`1943` cent = copper, `1942-P` nickel = unconditionally silver, missing `1979` SBA Wide/Narrow Rim, `20 Goldback`).

## Goals / Non-Goals

**Goals:**
- Promote mintage context, conditional rarity, survival estimates, cert population, and transition variants to indexed columns on `CollectionItem`.
- Maintain a single canonical set-template dataset powering both interactive Albums (`apps/registry`) and Completeness Reports (`collection_completeness`).
- Guarantee accurate transitional-year detection and legally clean separation between static survival estimates and dynamic PCGS/NGC population data.
- Bring Mobile `AlbumsScreen` and `ReportsScreen` to full functional parity with Web.

**Non-Goals:**
- Scraping proprietary PCGS/NGC population report tables or copying copyrighted album artwork.

## Decisions

### 1. Indexed Columns on `CollectionItem`, `StaticNumismaticSpec`, and Slot Models
Add to `CollectionItem`:
- `key_date_tier` (`CharField(20)`: `COMMON`, `SEMI_KEY`, `KEY_DATE`, `CONDITIONAL_RARITY`, default `COMMON`)
- `survival_estimate_total` (`PositiveBigIntegerField`, null=True)
- `survival_estimate_ms65` (`PositiveBigIntegerField`, null=True)
- `cert_population` (`PositiveIntegerField`, null=True) — backfilled from `attributes["cert_population"]`
- `cert_population_higher` (`PositiveIntegerField`, null=True) — backfilled from `attributes["cert_population_higher"]`
- `transition_variant` (`CharField(48)`, default `""`) — e.g. `COPPER_LARGE_DATE`, `COPPER_SMALL_DATE`, `ZINC_LARGE_DATE`, `ZINC_SMALL_DATE`, `WAR_SILVER`, `CUPRONICKEL`, `STEEL`, `WIDE_RIM`, `NARROW_RIM`, `SILVER_40`, `SILVER_90`, `CLAD`

Composite workspace-scoped B-tree indexes on `CollectionItem`:
- `(workspace, mintage)`
- `(workspace, is_key_date)`
- `(workspace, key_date_tier)`
- `(workspace, survival_estimate_ms65)`
- `(workspace, year, mint_mark)`
- `(workspace, series)`

Add `survival_estimate_total`, `survival_estimate_ms65`, and `key_date_tier` to `StaticNumismaticSpec`.
Add `slot_tier` (`CharField(16)`: `KEY_DATE`, `SEMI_KEY`, `COMMON`, `VARIETY`, default `COMMON`) to both `RegistrySlot` and `CollectionPackSlot` (keeping `is_key_date` synced as `slot_tier in {"KEY_DATE", "SEMI_KEY"}`).

### 2. Single Canonical Set-Template Source
- Define normalized set-template definitions in canonical data files (feeding `static-corpus-relational-schema-and-build-pipeline`'s `data/corpus/` layout) and seed both `RegistryTemplate`/`RegistrySlot` and `CollectionPack`/`CollectionPackSlot` from the exact same loader so counts, slot keys, labels, and `slot_tier` never diverge.
- Include repaired rows for all 44 templates (fixing column shifts on `SET-BUL-LUNAR`, `SET-BUL-GEIGER-SQ`, `SET-BUL-VALCAMBI`, `SET-CUR-SIL-CERT`, `SET-CUR-USN-RED`, `SET-CUR-GB-STATE`, `SET-WLD-CAN-1967`, `SET-TCG-PKM-BASE`, and correcting `2000-P` Cheerios Sacagawea Dollar).
- Expand `dansco-7070-us-type-set` from 30 to the full 76 core U.S. type slots (Half Cents, Large Cents, Flying Eagle/Indian/Lincoln Cents, Two Cents, Three Cents Silver/Nickel, Half Dimes, Shield/Liberty/Buffalo/Jefferson Nickels, Bust/Seated/Barber/Mercury/Roosevelt Dimes, Twenty Cents, Quarters, Half Dollars, Dollars, and Modern Issues).
- Add Whitman Lincoln Cent Folder #1 (1909–1940) and #2 (1941–1974) templates.

### 3. Transitional-Year Bug Fixes & Scale Prompts
- `1943` Lincoln Cent: return `STEEL` (`2.70 g`, magnetic) by default, with an explicit rare wrong-planchet alert for non-magnetic `3.11 g` bronze.
- `1942-P` Jefferson Nickel: return `DUAL_COMPOSITION` requiring visual check for the large `P` above Monticello (`35% silver`, `0.05626 ozt`) vs. no mintmark (`cupronickel`, `0% silver`).
- `1979-P` Susan B. Anthony Dollar: add `WIDE_RIM` (Near Date — `1` in `1979` nearly touches rim) vs. `NARROW_RIM` check.
- `1982` Lincoln Cent: prompt `3.11 g` copper vs. `2.50 g` zinc and Large vs. Small Date (`1982-D Small Date Copper` key-error alert).
- `1965–1970` Kennedy Half Dollar: `40% silver` (`0.1479 ozt`) check vs. `1971+` clad (except silver proof/mint sets).
- Goldbacks: fix `collection_completeness.py` to official denominations `("1/4", "1/2", "1", "2", "5", "10", "25", "50", "100")` — removing `"20"`.

### 4. Clean-Room Survival vs. Dynamic Population Boundary
- `survival_estimate_total` and `survival_estimate_ms65` are clean-room static estimates compiled into the corpus.
- `cert_population` and `cert_population_higher` are strictly hydrated from authorized live cert lookups (`PublicCertIdentity` / `StaticGradingReference`), never scraped.
- UI computes `conditional_rarity_ratio = survival_estimate_ms65 / mintage` dynamically when both are present, flagging `CONDITIONAL_RARITY` items clearly for collectors and dealers.

## Risks / Trade-offs

- **Backfilling `cert_population` from JSON:** Migration parses strictly numeric integers from `attributes["cert_population"]`/`cert_population_higher`, ignoring malformed values and preserving `attributes` untouched during transition.
- **Unifying `RegistryTemplate` and `CollectionPack`:** Existing user `UserAlbumSet` and `AlbumSlotAssignment` rows reference `RegistrySlot` IDs; seeding updates slots by `(template, position)` / `slot_key` idempotently so user assignments never orphan.
