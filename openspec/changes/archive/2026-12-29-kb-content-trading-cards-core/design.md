# Design: Real TCG checklists and per-grader standards

## Context

`compile_tcg_packs.py` discards its bulk flag. `ocr.py` never emits `set_code`. `pricing_sync.py` skips some compiled rows because game names differ.

## Goals / Non-Goals

**Goals:**

- Checklists that stay complete without manual entry.

**Non-Goals:**

- Sports cards and further games (`kb-content-trading-cards-expansion`).

## Decisions

### 1. Sources

MTGJSON for Magic and TCGdex for Pokémon, both MIT. YGOPRODeck only after written permission or a recorded legal decision.

### 2. Runtime import

Load into the database from scheduled jobs and build packs from there, keeping hundreds of thousands of rows out of git.

### 3. One game vocabulary

Normalize game identifiers across catalog and pricing.

## Risks / Trade-offs

- **Yu-Gi-Oh! permission refused** → Keep live lookup only and report the gap.
- **Database and pack size** → Store compact columns and allow pack selection by era.

## Migration Plan

1. Import alongside existing rows, map them to imported identifiers, then retire curated duplicates.
