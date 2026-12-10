# Spec Delta

## ADDED Requirements

### Requirement: Platform Gemini is an optional subprocessor
The privacy subprocessor table and the pricing or features copy that mentions scan identification SHALL distinguish platform Gemini, which Stacker Stash calls with a server key when the vault has no vision BYOK key, from customer BYOK providers. Platform Gemini SHALL be marked optional. The copy SHALL state that photos sent on that path are processed by Google for identification and are not used as a marketing gallery.

#### Scenario: Visitor reads who sees a scan
- **WHEN** a visitor opens `/privacy` after this change
- **THEN** the table includes an optional Google Gemini row for platform identification, separate from the BYOK AI row

#### Scenario: Pricing mentions the included scan allowance
- **WHEN** a visitor views `/pricing`
- **THEN** Free, Plus, Unlimited, Dealer Pro, and Dedicated show 10, 100, 500, 2000, and 5000 platform scans per month, and BYOK is described as not counted against that allowance
