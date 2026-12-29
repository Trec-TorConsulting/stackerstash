# Design: Replace the Pokémon TCG API

## Context

`lookup_pokemon_tcg_card` and `_select_pokemon_tcg_price` in `providers.py` serve appraisal. `reference_sync.py` syncs sets and flagship checklists. TCGdex (`api.tcgdex.net/v2`) is keyless and MIT licensed, and returns per-variant TCGplayer identifiers and USD prices. Some set codes differ (`sv1` versus `sv01`).

## Goals / Non-Goals

**Goals:**

- Cut over well before the shutdown with no loss of links between items and cards.

**Non-Goals:**

- Importing the full Pokémon checklist (`kb-content-trading-cards-core`).

## Decisions

### 1. TCGdex over Scrydex

TCGdex is free and permits local storage. Scrydex is paid and its terms bar mirroring without written permission.

### 2. Checked-in crosswalk

Build `data/corpus/crosswalks/pokemon_sets.csv` by matching set name and release date, and review it by hand. Runtime fuzzy matching is unsafe.

### 3. Keep internal keys

Preserve existing `ref_key` values and add `tcgdex_id`, so items and price rows stay attached.

### 4. TCGCSV as price fallback

When TCGdex has no price but the variant has a TCGplayer id, the existing local pricing path can supply it.

## Risks / Trade-offs

- **TCGdex outage** → Cache responses and fall back to local records.
- **Rarity labels differ** → Map labels to the existing vocabulary where equivalent.

## Migration Plan

1. Deploy the provider behind a setting and compare results for a sample of cards.
2. Switch over, run the sync, then delete stored keys in a later migration.
3. Rollback before March 1, 2027 is the setting. After that date, rely on local records.
