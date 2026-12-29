# Spec Delta

## ADDED Requirements

### Requirement: Appraisal takes catalog facts from data sources
Appraisal SHALL fill empty non-user catalog fields from a confident corpus match and local analyzers first, then from external catalog providers, and SHALL leave remaining catalog fields empty.

#### Scenario: Static first
- **WHEN** both the corpus and an external provider have a mintage
- **THEN** the corpus value is stored

#### Scenario: No source
- **WHEN** no data source has a designer
- **THEN** designer stays empty

## MODIFIED Requirements

### Requirement: AI appraisal runs only for uncovered details
The system SHALL call the multimodal AI provider only when a detail gap remains after deterministic sources. A gap is a raw grade that is neither user-locked nor covered by an exact photo observation, a missing narrative field, or the lack of a non-melt market quote. Melt alone SHALL NOT close the market gap for a coin, note, or card. A valid `LOCAL_PRICE_REGISTRY` match SHALL close the market gap while leaving uncovered raw grades open. Empty catalog spec fields SHALL NOT open a gap.

#### Scenario: Fully covered slab is not sent to AI
- **WHEN** appraisal of a certified coin already has a price-guide or `LOCAL_PRICE_REGISTRY` quote, filled specs, a certified grade, and narrative fields
- **THEN** the system makes no AI provider request, leaves those fields unchanged, and records `SKIPPED_COVERED` in the valuation audit

#### Scenario: Numismatic coin with only melt still calls AI
- **WHEN** appraisal of a coin has a melt value, no guide, `LOCAL_PRICE_REGISTRY`, or comp quote, and empty specs
- **THEN** the system calls the AI provider and does not finish on melt alone

#### Scenario: Vault peer median does not close the market gap
- **WHEN** the only non-melt figure is a median of other items in the same vault
- **THEN** the market gap stays open and AI is still eligible

#### Scenario: Covered grade forces a text-only AI call
- **WHEN** a raw grade is user-locked or already stored for the current exact photo bytes, and a market gap remains
- **THEN** the AI request omits the photos and does not replace the stored grade

#### Scenario: Bullion with a dealer quote and full specs skips AI
- **WHEN** a cataloged round has fine weight, a dealer, `LOCAL_PRICE_REGISTRY`, or exchange benchmark, no empty enrichable spec, no raw-grade gap, and narrative fields
- **THEN** the system records `SKIPPED_COVERED` and does not call the AI provider

#### Scenario: Skipped AI performs no provider call
- **WHEN** the checklist is covered
- **THEN** the appraisal completes with no outbound AI HTTP request and does not count a platform vision unit

#### Scenario: Empty specs alone do not call AI
- **WHEN** every market, grade and narrative need is covered and a catalog spec field is empty
- **THEN** the system records `SKIPPED_COVERED` and makes no AI request

## REMOVED Requirements

### Requirement: Appraisal merges local static reference specs before guessing
**Reason**: AI no longer fills catalog facts.

**Migration**: Replaced by "Appraisal takes catalog facts from data sources".
