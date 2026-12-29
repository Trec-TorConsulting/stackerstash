# Design: US coins: programs, commemoratives, sets and specialist areas

## Context

`us_classic_commemoratives.json` and `us_modern_commemoratives.json` are partial. `us_innovation_dollars.json` is per year. `PRIVY_MARK_CATALOG` matches by regex.

## Goals / Non-Goals

**Goals:**

- Issue-level completeness for federal programs and a bounded, honest scope for specialist areas.

**Non-Goals:**

- Exhaustive die-level coverage of specialist areas.

## Decisions

### 1. Federal sources

Use Mint reports and product pages for programs and sets.

### 2. Specialist scope first

Write each area's checklist around commonly traded types before loading, so the work has an end.

### 3. Patterns

Cover major Judd-era types from public-domain literature. License numbers only if a rights holder agrees; otherwise identify by description.

## Risks / Trade-offs

- **Rights unavailable for a specialist catalog** → Ship descriptive type records and mark numbers unavailable.
- **Volume of commemorative data** → Load in batches by decade.

## Migration Plan

1. Release per program. Replace regex privy detection after parity checks.
