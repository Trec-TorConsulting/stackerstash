# Proposal: Sports cards, card defects, more games and sealed product

## Why

Sports cards have no licensed checklist, card errors and counterfeits are nearly undocumented, other games and languages are missing, some certification formats reject real numbers, and non-sport and sealed products are unsupported.

## What Changes

- Import licensed sports checklists with parallels, print runs and card features.
- Add card errors, defects, alterations and counterfeit checks.
- Add further games and non-English printings.
- Validate certification formats and store true card sizes.
- Support non-sport cards and sealed product.

## Capabilities

### New Capabilities

- `trading-card-expansion`: Sports, specialty and condition knowledge for trading cards

### Modified Capabilities

None.

## Impact

- `data/corpus/slab_and_barcode_rules.csv`, `catalog/models.py`, `catalog/reference_data/cert_patterns.py`, `storage_fit.py`, `authentication.py`, importers, card forms on both clients.

## Dependencies

- Requires `kb-content-trading-cards-core`.
