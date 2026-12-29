# Design: Corpus-grounded identification and fallback telemetry

## Context

`IDENTIFICATION_PROMPT` and `OLLAMA_IDENTIFICATION_PROMPT` in `vision/services.py` embed Goldback weights, 2026 specifications and privy lists. `_build_corpus_rag_context` adds up to three strings. `coverage_gaps` opens a `specs` gap and `valuation/services.py` merges `inferred_specs` with `AI` provenance. `escalation_reasons` are returned but not aggregated.

## Goals / Non-Goals

**Goals:**

- Keep one AI call in the common path and stay inside the existing 35 second budget.

**Non-Goals:**

- Removing AI from grading, condition, market estimation or narrative. Changing BYOK set learning.

## Decisions

### 1. Single call with candidates

Send candidates with the first call. A mandatory observe-then-select pair doubles cost and latency.

### 2. Lexical plus structured retrieval

Use Postgres full-text and trigram indexes with structured filters, fused with visual scores. A separate search service is unnecessary at this size.

### 3. Strict on catalog facts

Leaving gaps empty is the stated product direction. Stamped or printed values remain usable because they are observations.

### 4. Existing AI-sourced values

Keep them, label them, and let hydration replace them when data arrives. Bulk deletion would remove information users may rely on.

### 5. Telemetry table

Store events in their own table with 180-day retention and daily rollups.

## Risks / Trade-offs

- **Sparse coverage lowers completeness early** → Roll out per category as content lands, using the configuration switch.
- **Users relied on AI-filled specs** → Show that the field is not in the catalog and allow manual entry.
- **Weaker models ignore the schema** → Validate strictly and fall through the provider cascade.

## Migration Plan

1. Ship retrieval and telemetry in shadow mode, compare, then enable per category. Rollback is the configuration switch.
