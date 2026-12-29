# Design: Refiners, bars, tax rules, scrap and hallmarks

## Context

`bullion_refiners.csv` spells accreditation 30 ways. `TAX_REPORTING_THRESHOLDS_1099B` predates the current IRS test. `serial_rules.py` covers only Geiger.

## Goals / Non-Goals

**Goals:**

- Accurate trade context with explicit dates and sources.

**Non-Goals:**

- Tax filing, Form 8300 and state sales tax.

## Decisions

### 1. LBMA license

Seek a license for the Good Delivery lists. Without it, record only statuses that refiners publish themselves and mark the rest unknown.

### 2. Rules as data

Conditions are declarative records evaluated by a small engine.

### 3. Rhodium pricing

Support the metal even when no spot feed exists, showing no melt value.

## Risks / Trade-offs

- **Rules go stale** → Attach review intervals through corpus stewardship.
- **Adding enum values affects many consumers** → Audit every metal and unit switch.

## Migration Plan

1. Additive migrations for metals and units, then content in batches.
