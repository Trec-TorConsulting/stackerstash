# Design: World silver, calendars, numerals and legends

## Context

`detect_transition_year_metal` handles only US and Canadian rules. `COUNTRY_ALIASES` has 18 entries. `world_constitutional_silver.json` has four rows.

## Goals / Non-Goals

**Goals:**

- Deterministic handling of the world silver most often held, and of foreign dates generally.

**Non-Goals:**

- Date-by-date mintages for world coins.

## Decisions

### 1. Sources

National mint publications and historical coinage laws. Numista data is stored only with written permission; otherwise it remains a live lookup.

### 2. Ranges for lunar calendars

Return the Gregorian span instead of guessing one year.

### 3. One implementation, shared tables

Keep era and reign tables in the corpus and verify the Python and TypeScript code with shared cases.

### 4. Legends

Seed from Nomisma and Wikidata and extend by hand.

## Risks / Trade-offs

- **OCR support for some scripts** → Record which scripts on-device OCR can read and rely on AI transcription for the rest.

## Migration Plan

1. Load per country and retire the hardcoded Canadian and Mexican rules once parity tests pass.
