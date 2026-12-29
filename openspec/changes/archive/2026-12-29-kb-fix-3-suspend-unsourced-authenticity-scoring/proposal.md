# Proposal: Suspend unsourced authenticity scoring

## Why

The 32 acoustic ping profiles cite no source and mostly disagree with published frequencies. The Silver Eagle target is 4,680 Hz against about 3,740 Hz published, so a genuine coin fails. Exact reed-count matching and a pass-by-default evaluator can also mislead collectors about authenticity.

## What Changes

- **BREAKING** Stop scoring acoustic ping results and hide ping targets and reference tones unless a profile is backed by measurements.
- Stop scoring reed counts unless the expected count is sourced for that exact issue.
- Return an inconclusive result when no check could be evaluated.
- Re-evaluate stored verification results that depended on unsourced targets.
- Keep weight, dimension, specific gravity, magnet and counterfeit diagnostic checks.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `physical-authenticity-verification`: Gate ping and reed scoring on measured references
- `native-mobile-client`: Suspend live ping verdicts without measured profiles
- `server-reference-cache`: Limit exposed ping frequencies to measured profiles
- `api-first-platform-standard`: Scope served ping profiles to measured ones

## Impact

- `data/corpus/acoustic_ping_profiles.json`, `backend/apps/verification/`, `catalog/reference_data/authentication.py`, `catalog/hydration.py`, `catalog/spot_checks.py`.
- `frontend/src/lib/acousticPing.ts`, `frontend/src/components/VerificationLabPanel.tsx`, `frontend/src/pages/VerificationLabPage.tsx`, `mobile/src/utils/physicalAuth.ts`, `mobile/src/components/VerificationLabCard.tsx`.

## Dependencies

- Covers audit fix 3 and the reed-count item.
- Independent of the other fixes. `kb-content-bullion-core` later supplies sourced physical properties.
