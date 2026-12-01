# Spec Delta

## Purpose
Enforces tenant isolation on `CertLookupCache` and `TaxonomyNode` and replaces unvalidated `setattr` mass assignment in `create_item`/`update_item` with explicit field allowlists, enum checks, and numeric bounds.

## MODIFIED Requirements

### Requirement: Polymorphic item cataloging
The system SHALL enforce an explicit allowlist of user-editable fields on `create_item` and `update_item` (excluding system-managed AI/verification/valuation fields), validate all choice fields against `TextChoices`, and enforce non-negative/bounded numeric constraints (`weight_value >= 0`, `0 <= purity <= 1`, `market_value_unit >= 0`).

#### Scenario: Catalog a 1kg copper bar or Geiger silver slab
- **WHEN** a user creates a Bars/Ingots item with metal type Copper or Silver, weight, purity, mint/refiner, and optional assay serial number
- **THEN** the system persists the item with normalized troy-ounce and gram metal weight for valuation

#### Scenario: Catalog a paper banknote
- **WHEN** a user creates a Paper Currency item with country, denomination, series year, serial number, and grade or PMG/PCGS Banknote certification
- **THEN** the system persists the banknote record with zero bullion melt weight and searchable serial/series metadata

#### Scenario: Catalog a trading or Pokémon card
- **WHEN** a user creates a `CARD` item with franchise/game, set name, card number, rarity, finish/parallel, edition, and optional raw condition or PSA/BGS/CGC/SGC/TAG certification
- **THEN** the system persists the card record with zero bullion melt weight and searchable card metadata

#### Scenario: Catalog a graded slab
- **WHEN** a user creates a Graded Slab item with grading service (PCGS, NGC, PMG, CACG, ANACS, PSA, BGS, CGC, SGC, TAG, etc.), certification number, and numeric or adjectival grade
- **THEN** the system stores the certification tuple and enables cert verification links and lookups

#### Scenario: Prevent duplicate slab certification/barcode numbers per workspace
- **WHEN** a user creates or updates an item with a non-empty `cert_number` that already exists in the same workspace (case-insensitive, trimmed)
- **THEN** the system rejects the request with `409 Conflict` and enforces uniqueness at the database level via `uniq_workspace_cert_number` (while allowing empty `cert_number` values and identical `cert_number` values across different workspaces)

#### Scenario: System-managed fields and invalid enums rejected on item create or update
- **WHEN** a caller sends `POST /api/v1/catalog/items` or `PATCH /api/v1/catalog/items/{item_id}` with `ai_confidence`, `photo_verification_status`, an invalid `category` enum, or `purity > 1`
- **THEN** the system rejects invalid enums/bounds with HTTP 400/422 and ignores or rejects system-managed fields instead of applying raw `setattr`

## ADDED Requirements

### Requirement: Tenant isolation for CertLookupCache and TaxonomyNode
The system SHALL require a non-nullable `workspace` on `CertLookupCache` (including inside `identify_images()`), restrict `POST /api/v1/catalog/taxonomy/seed` to staff/superusers, and prevent user inputs or LLM outputs from creating global `TaxonomyNode` rows.

#### Scenario: Vision identification scopes CertLookupCache strictly to active workspace
- **WHEN** `identify_images()` looks up or stores a certification cache entry
- **THEN** `lookup_cert_cache()` and `store_cert_cache()` require a non-null `workspace` and never read from or write to a shared global `workspace=None` bucket

#### Scenario: Workspace editor or LLM fallback cannot pollute global TaxonomyNode tree
- **WHEN** a workspace editor creates/updates an item with a custom `taxonomy_path`, calls `POST /api/v1/catalog/taxonomy/seed`, or triggers Ollama auto-sort
- **THEN** `POST /taxonomy/seed` denies non-staff callers with HTTP 403 and custom/LLM paths never insert rows into the shared global `TaxonomyNode` table
