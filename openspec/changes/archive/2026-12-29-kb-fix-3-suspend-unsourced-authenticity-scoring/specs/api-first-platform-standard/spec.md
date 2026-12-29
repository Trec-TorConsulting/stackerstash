# Spec Delta

## MODIFIED Requirements

### Requirement: Backend-authoritative verification profiles and verdicts
The backend SHALL serve canonical measured acoustic ping profiles and physical authenticity tolerance tables through the reference API and compiled offline corpus delta sync. Final pass/fail/suspicious verification verdicts SHALL be computed exclusively by the backend verification evaluator (`apps/verification/evaluator.py`), and clients SHALL NOT maintain divergent static tolerance JSON files as the authoritative source.

#### Scenario: Acoustic ping profile retrieved from backend reference source
- **WHEN** Web PWA, iOS Native, or Android Native performs an acoustic ping test on an item with a measured profile
- **THEN** target frequency profiles originate from the backend reference data (or synced offline corpus snapshot), and submitting measurements produces the canonical backend verdict
