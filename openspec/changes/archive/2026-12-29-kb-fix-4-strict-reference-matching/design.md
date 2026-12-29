# Design: Strict reference matching

## Context

`_load_coin_master_index` overwrites duplicates and `_lookup_coin_master_row` falls back to `P`. `_mint_matches` treats a blank row mint as a wildcard. `_lookup_compiled_tcg_card` falls back to the first name in the title, and `_match_from_database` returns any card for a bare set code. `lookup_star_note_run` uses `icontains`, strips suffixes and picks the smallest run. Callers default to `$1`.

## Goals / Non-Goals

**Goals:**

- Prefer no answer over a wrong one on every path that writes to items.

**Non-Goals:**

- Country scoping of serial analysis (`kb-content-paper-money-core`).
- Canonical issue identifiers (`kb-foundation-1-canonical-corpus`).

## Decisions

### 1. Index lists of candidates

Store all rows per key and resolve explicitly. Choosing a preferred row would hide conflicts.

### 2. Small unmarked-era table

Encode the Philadelphia unmarked periods in one helper now and move it to mint data in the foundation change.

### 3. Normalize before comparing

Compare denominations as numbers and series in canonical form.

### 4. Shared fixtures

One JSON file of matching cases consumed by pytest and both client suites keeps three implementations aligned.

## Risks / Trade-offs

- **Fewer automatic fills** → Ambiguous candidates can still be offered as suggestions.
- **Blank mints that meant "any"** → Audit retained rows and mark genuine all-mint varieties `ANY`.

## Migration Plan

1. Ship the code change and bump the match cache version. Rollback is a revert.
