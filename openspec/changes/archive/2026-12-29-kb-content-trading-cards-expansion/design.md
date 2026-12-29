# Design: Sports cards, card defects, more games and sealed product

## Context

Card features live in free text and OCR tokens. `slab_and_barcode_rules.csv` limits some graders to 7 to 10 digits. `authentication.py` has one card counterfeit profile.

## Goals / Non-Goals

**Goals:**

- A model ready for commercial data and useful condition guidance regardless of licensing.

**Non-Goals:**

- Building sports checklists by hand or scraping.

## Decisions

### 1. Provider selection

Evaluate providers on license scope, coverage and cost, behind a provider-neutral importer interface.

### 2. Features independent of data

Ship item fields first so users benefit before a license is signed.

## Risks / Trade-offs

- **Cost of sports data** → Start with a narrow licensed scope.

## Migration Plan

1. Additive migrations, then one provider or game at a time.
