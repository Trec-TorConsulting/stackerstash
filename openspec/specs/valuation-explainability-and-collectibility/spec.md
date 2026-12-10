# valuation-explainability-and-collectibility Specification

## Purpose
Provides transparent "Why It's Valued Here" breakdowns, melt-vs-premium analytics, multimodal AI photo/condition analysis, and collectibility/hold thesis insights in a modern collector-grade UI.

## Requirements

### Requirement: Multimodal AI valuation and collectibility analysis
The system SHALL pass the item's uploaded obverse, reverse, and slab photos (when present) together with item metadata to the AI appraisal provider and extract structured valuation range, itemized `valuation_drivers`, `collectibility_tier`, and `hold_outlook`.

#### Scenario: Multimodal appraisal with obverse and reverse photos
- **WHEN** an item has uploaded photos and AI appraisal runs
- **THEN** the AI request includes the image data and returns `low_usd`, `mid_usd`, `high_usd`, `valuation_drivers`, `collectibility_tier`, and `hold_outlook`

#### Scenario: Text-only fallback when no photos exist
- **WHEN** an item has no uploaded photos and AI appraisal runs
- **THEN** the AI request uses item metadata alone and notes in `valuation_drivers` that surface condition was not visually inspected

### Requirement: Melt vs. collector premium and range breakdown
The system SHALL compute and expose `collector_premium_pct` (percentage above melt), `market_value_low`, `market_value_high`, `valuation_confidence`, and per-source quotes on item detail responses.

#### Scenario: Displaying valuation breakdown for a semi-numismatic coin
- **WHEN** an item has a melt value of $28.50 and a market value of $175.00
- **THEN** the Valuation Breakdown UI displays the melt floor, the collector premium ($146.50 / +514.0%), the Low–High market range, and a visual Melt vs. Collector Premium proportion bar

### Requirement: "Why It's Valued Here" rationale card
The system SHALL render a dedicated "Why It's Valued Here" section on the item detail page listing concrete value drivers, an expandable source comparison table covering all evaluated, search-grounded, and unconfigured sources with explicit status badges, last appraisal timestamp, and an explicit breakdown of blended real-world comps (realized sold average, active asking mean, and blended market value). When AI does not run, drivers SHALL be built from the quotes actually used. Drivers SHALL NOT describe luster, wear, or surface condition unless a photo grade rationale or an AI appraisal in this run supplied that observation.

#### Scenario: Viewing value drivers on ItemDetailPage
- **WHEN** a collector opens an item that has been appraised
- **THEN** the UI displays bulleted value drivers (such as mintage scarcity, grade/slab premium, spot sensitivity, or realized comp range) and lists each evaluated source's quote or status

#### Scenario: Viewing blended real-world comps breakdown
- **WHEN** an appraisal incorporates dual-stream eBay comps with both sold sales and active asking listings
- **THEN** the Valuation Breakdown UI displays a dedicated comps card or driver detailing the realized sold average ($P_{	ext{sold}}$ across $N_{	ext{sold}}$ sales), active asking mean ($P_{	ext{ask}}$ across $N_{	ext{ask}}$ listings), and the resulting blended market value

#### Scenario: Viewing full source comparison with unconfigured status
- **WHEN** a collector expands the Source Comparison drawer
- **THEN** the drawer displays evaluated quotes alongside unconfigured available sources (e.g., eBay Comps, Greysheet, PCGS) with clear status tags indicating whether a source was evaluated, search-grounded, or requires API keys in Settings

#### Scenario: Skipped AI still lists the guide and the melt
- **WHEN** an appraisal skips AI and used a melt value plus a Greysheet quote
- **THEN** the drivers name those sources and their amounts, and they do not mention wear or luster

### Requirement: Collectibility tier and hold thesis card
The system SHALL classify each appraised item into a `collectibility_tier` (`BULLION`, `SEMI_NUMISMATIC`, `KEY_DATE_COLLECTIBLE`, `NUMISMATIC`) and display an actionable `hold_outlook`. A key-date flag SHALL set `KEY_DATE_COLLECTIBLE`. A bar or round within 15% of melt, and not a key date, SHALL be `BULLION`. A coin or note above 2× melt, or with no melt, SHALL be `NUMISMATIC`, unless it is a key date. Other melt-plus-premium coins SHALL be `SEMI_NUMISMATIC`. Paper cards SHALL NOT be `BULLION`. When AI does not run, the hold outlook SHALL be one or two sentences from the tier, the premium over melt, and grading ROI when a graded value already exists. The system SHALL NOT invent a graded price.

#### Scenario: Viewing collectibility thesis for a raw key-date coin
- **WHEN** an unslabbed key-date coin is appraised
- **THEN** the Collectibility & Hold Thesis card displays its tier badge, hold rationale, and actionable upside note (such as potential value impact of third-party grading)

#### Scenario: Cataloged round near melt is bullion without AI
- **WHEN** a round is within 15% of melt, is not a key date, and AI is not called
- **THEN** the tier is `BULLION` and the hold outlook describes spot-tracked liquidity

#### Scenario: Coin far above melt is numismatic
- **WHEN** a coin's market value is above 2× melt and it is not flagged as a key date
- **THEN** the tier is `NUMISMATIC`

#### Scenario: Unknown grading upside is not invented
- **WHEN** no guide tier or stored estimate provides a graded value
- **THEN** the hold outlook says grading upside is unknown and `grading_upside_usd` is not fabricated

### Requirement: Valuation Freshness and Manual Lock Controls
The UI SHALL display when an item's market value was last updated (`valued_at`), highlight stale valuations, and provide a one-click re-appraise action as well as a manual value lock/override toggle.

#### Scenario: Stale valuation indicator
- **WHEN** an item's `valued_at` timestamp exceeds the configured freshness threshold (e.g., 7 days)
- **THEN** the item detail and collection views SHALL display a stale-valuation indicator with a quick action to re-appraise.

### Requirement: Explainability fields remain when AI is skipped
The system SHALL still show the valuation range, value drivers, collectibility tier, and hold outlook after an appraisal that did not call the AI provider. Those fields SHALL come from the deterministic sources and any already stored values. The UI cards SHALL NOT be blank solely because the provider was skipped.

#### Scenario: Re-appraisal without an AI call keeps the thesis card
- **WHEN** a collector re-appraises an item whose detail checklist is already covered
- **THEN** the item detail page still shows drivers, a tier badge, and a hold outlook from the stored or rule-produced values

#### Scenario: Skipped AI does not clear a prior photo rationale
- **WHEN** an item already has an estimated-grade rationale and the new appraisal skips AI
- **THEN** that rationale remains on the item

### Requirement: Deterministic catalog title
The system SHALL build a catalog title from year, mint mark, series or denomination, and slab grade, with no hype words. A `USER` title SHALL win. An AI title from an AI call in the same appraisal SHALL win over the rule title. Otherwise the rule title MAY replace an empty or `AUTO` title. Provenance for a rule title SHALL be `RULE`.

#### Scenario: User title is kept
- **WHEN** title provenance is `USER`
- **THEN** appraisal does not replace the title

#### Scenario: Empty title becomes the rule title
- **WHEN** the title is empty, AI did not run, and year and denomination are known
- **THEN** the item title is the rule title and provenance is `RULE`
