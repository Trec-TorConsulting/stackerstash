# Design: Mint errors, major varieties, damage and designations

## Context

`error_classification` has 41 raw values. `pmd_triage_tree.json` has 14 outcomes. `designation_eligibility.json` matches substrings. `parse_details_grade` maps unknown reasons to `GENUINE`.

## Goals / Non-Goals

**Goals:**

- A trustworthy base that later variety expansion reuses.

**Non-Goals:**

- Overlays, additional series and grade guides (`kb-content-varieties-errors-expansion`).

## Decisions

### 1. Checklist of widely recognized varieties

Start with varieties commonly attributed on major grading labels for the series already covered, written in original words.

### 2. Licensing track

Request licenses from CONECA and other holders in parallel. VAMworld's non-commercial terms exclude it without a separate agreement.

### 3. Keep `PMD_RULED_OUT`

Retain the stored status for compatibility and add a classification value for mint-made oddities.

### 4. Generic attribution storage

Store identifiers as system and code pairs so new systems need no columns.

## Risks / Trade-offs

- **License refused** → Limit coverage to individually verified facts in original wording after legal review.
- **Existing items use old classes** → Map them in a migration and keep the original text.

## Migration Plan

1. Add vocabularies and migrate items, then load content and switch triage and eligibility together on all clients.
