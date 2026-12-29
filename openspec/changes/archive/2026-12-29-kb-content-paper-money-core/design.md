# Design: US star runs, series data, note errors and Goldbacks

## Context

`NOTE-US-003` holds the wrong prefix table. `FRN_SIGNATURE_MATRIX` starts in the 1990s and `validate_frn_signatures` is unused. `analyze_us_serial` callers pass only the serial. Three OCR regexes accept one prefix letter.

## Goals / Non-Goals

**Goals:**

- Trustworthy production data for modern US notes.

**Non-Goals:**

- Pre-report star runs that exist only in private compilations, unless permission is obtained.

## Decisions

### 1. Parse reports in an importer

Archive source files with hashes and send format changes to review.

### 2. Combined runs

Group consecutive ranges of the same series, denomination, district and block.

### 3. Goldback source

Use the issuer's published specifications and record facts in original form.

## Risks / Trade-offs

- **Report formats vary by year** → Version the parser and reconcile totals.

## Migration Plan

1. Ship parsing and scoping first, then data.
