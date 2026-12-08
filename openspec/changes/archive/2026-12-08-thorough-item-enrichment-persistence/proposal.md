# Proposal

## Why

Stacker Stash aims to be a one-stop shop for collectors and dealers: if the platform has factual information about an item—or can obtain it from local reference, cert/catalog APIs, or appraisal—it must persist that information on the user’s item and surface it in the product. Today many fields exist on `CollectionItem` but stay empty after scan (static match specs dropped, variety/Friedberg/fancy-serial not on `ItemOut`, key-date only implied by AI tier).

## What Changes

- **Hydrate items thoroughly**: on identify, create/update, and appraisal, copy all available factual specs onto the item (mintage, mint mark, composition, dimensions, designer, catalog numbers, key-date flag, variety/error candidates or attributions, paper Friedberg/Pick/fancy serial tags) when fields are empty or non-USER.
- **Expose everything stored**: extend item API and detail UI so variety numbers, error type, Friedberg/Pick, fancy serial tags, key-date, authentication/risk hints, and provenance are visible and editable where appropriate.
- **Never drop known facts**: static match and transition-year metal results that today stay on the candidate/match blob MUST be written through to persisted item fields with `specs_provenance`.
- **Backfill path**: provide a workspace-scoped re-enrichment job/command to fill empty fields on existing inventory from local reference (and optional BYOK) without overwriting USER edits.
- Depends on (or pairs with) `complete-static-reference-catalog` for corpus depth; this change owns persistence and user-facing completeness even when only partial local data exists.

## Capabilities

### New Capabilities
- `item-reference-hydration`: End-to-end rule that available factual reference/enrichment data is persisted onto collection items and kept thorough across intake, appraisal, and backfill.

### Modified Capabilities
- `numismatic-specs-enrichment`: Require static-match and local rules to populate item spec fields (not only Numista/PCGS/AI); preserve USER; expand merge coverage to variety/error/paper fields where modeled.
- `vision-identification`: Identify/save candidates MUST carry and retain enrichable spec fields from static match for review and persistence.
- `catalog-inventory`: `ItemIn`/`ItemOut` (and detail UX) SHALL expose the full thoroughness field set collectors need (variety attributions, paper catalog numbers, key-date, fancy serial tags, provenance).
- `banknote-specs-and-catalog`: Fancy serial / Friedberg / Pick results SHALL be persisted on the item when detected, not only returned from reference APIs.
- `multi-source-appraisal-engine`: Appraisal merge SHALL include local static reference as a first-class spec source alongside PCGS/Numista/AI.

## Impact

- Backend: `vision/services.py` identify cascade, `catalog/api.py` schemas, `valuation/services.py` `_merge_enriched_specs` / `appraise_item`, `grading` variety fields, optional backfill management command/API
- Frontend/mobile: Item detail panels, scan review forms showing enriched specs before save
- Data: new/denormalized item fields only if missing (e.g. `is_key_date`); prefer existing columns/`attributes`/`specs_provenance`
- No commercial price-guide storage; thoroughness is factual metadata + existing valuation explainability
