## ADDED Requirements

### Requirement: Identify responses attach deterministic spot checks
The Vision/OCR identify pipeline SHALL enrich matched and AI-identified candidates with deterministic `spot_checks` and `variety_candidates` from the static corpus before returning them to the client.

#### Scenario: Static match and Vision enrichment both carry spot_checks
- **WHEN** an item is identified via `LOCAL_CATALOG` or enriched via `_enrich_candidate_from_catalog`
- **THEN** the returned candidate includes `spot_checks` derived from the compiled static knowledge base without calling external APIs
