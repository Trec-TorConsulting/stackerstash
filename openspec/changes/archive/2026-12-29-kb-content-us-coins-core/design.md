# Design: US coins: valid issues, mintages, finishes and 2026

## Context

US data is spread over `coin_master_catalog.csv`, `us_series_master.csv` and about 35 packs. `us_circulating.py` hardcodes 2026 dime and half specifications.

## Goals / Non-Goals

**Goals:**

- Complete issue-level coverage of regular federal coinage.

**Non-Goals:**

- Commemoratives, per-design modern programs and annual sets (`kb-content-us-coins-expansion`).

## Decisions

### 1. Sources

US Mint production and sales figures for recent years; Annual Reports of the Director of the Mint and the Treasury's 1792 to 1965 compilation for history; 31 U.S.C. 5112 for statutory specifications. Secondary sites are for cross-checking only.

### 2. Transcribe with double entry

Historic tables are keyed from scans and checked by a second pass and by comparing yearly totals.

### 3. Combined figures

When a report combines finishes or varieties, store the figure on an aggregate and leave issue mintage empty with that reason.

### 4. Load order

2026 and modern circulating first, then twentieth century, then earlier series.

## Risks / Trade-offs

- **Disagreement between Mint reports and later scholarship** → Prefer the Mint figure and note the documented alternative.
- **Ongoing 2026 releases** → Register the schedule as an intake feed.

## Migration Plan

1. Release in batches by era, promoting each batch's checklist from target to required.
