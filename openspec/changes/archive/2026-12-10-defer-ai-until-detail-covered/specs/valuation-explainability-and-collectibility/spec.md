# Spec Delta

## ADDED Requirements

### Requirement: Explainability fields remain when AI is skipped
The system SHALL still show the valuation range, value drivers, collectibility tier, and hold outlook after an appraisal that did not call the AI provider. Those fields SHALL come from the deterministic sources and any already stored values. The UI cards SHALL NOT be blank solely because the provider was skipped.

#### Scenario: Re-appraisal without an AI call keeps the thesis card
- **WHEN** a collector re-appraises an item whose detail checklist is already covered
- **THEN** the item detail page still shows drivers, a tier badge, and a hold outlook from the stored or rule-produced values

#### Scenario: Skipped AI does not clear a prior photo rationale
- **WHEN** an item already has an estimated-grade rationale and the new appraisal skips AI
- **THEN** that rationale remains on the item
