## ADDED Requirements

### Requirement: Valuation and Recalibration Corpus Enrichment Parity
Both `backend/apps/valuation/services.py` and `recalibrate_vault_valuations.py` SHALL invoke `enrich_item_from_new_corpus_fields(item, save=False)` after static hydration so re-appraisals and CSV-imported items receive survival, refiner, physical auth, star-note, and card fields immediately without overwriting higher-priority provenance.

#### Scenario: Recalibration hydration populates corpus fields immediately
- **WHEN** `_apply_hydration()` runs on a bullion bar or coin item
- **THEN** `enrich_item_from_new_corpus_fields()` populates applicable `refiner_id`, `bar_dimensions_mm`, or `survival_estimate_total` fields immediately
