# Spec Delta

## MODIFIED Requirements

### Requirement: Gemini Search grounding for live market citations
The system SHALL support optional `google_search` tool grounding in both BYOK Gemini and Platform Gemini AI appraisals so returned market ranges and drivers can reference live auction and dealer listings, extract `groundingMetadata` into `grounded_comps`, and record `grounding_status` diagnostics in `ValuationHistory.raw_payload`.

#### Scenario: Grounded AI appraisal with Gemini key
- **WHEN** AI appraisal runs with a configured Gemini API key and search grounding enabled
- **THEN** the appraisal payload includes grounded comp citations (titles/URLs when returned) in `ValuationHistory.raw_payload`

#### Scenario: Platform Gemini appraisal supports search grounding
- **WHEN** Platform Gemini runs an appraisal with search grounding enabled and returns `groundingMetadata`
- **THEN** the appraisal extracts `grounded_sources` and `grounded_comps` rather than hardcoding an empty citation list

#### Scenario: Grounding fallback records diagnostic status
- **WHEN** Gemini search grounding returns no price citations or falls back to ungrounded JSON mode
- **THEN** `ValuationHistory.raw_payload` records a structured `grounding_status` diagnostic (`OK`, `NO_CITATIONS`, `FALLBACK`, or `DISABLED`)
