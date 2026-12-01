# Spec Delta

## ADDED Requirements

### Requirement: Native soft-assist parity with PWA contracts
The native Expo camera viewfinder SHALL implement the same soft-assist readiness contracts as the PWA (green reticle, haptic on transition to ready, manual shutter, on-green identify still) so product behavior stays in sync aside from unavoidable camera API differences.

#### Scenario: Native green and haptic
- **WHEN** readiness gates pass on the native viewfinder
- **THEN** the reticle turns green and a haptic pulse fires once per ready transition

#### Scenario: On-green identify from native
- **WHEN** readiness stays green for the steady window on native
- **THEN** the app uploads a downscaled still for identify and may show a candidate chip without auto-capturing

#### Scenario: Manual capture remains primary
- **WHEN** Guided / Auto-Snap is disabled
- **THEN** native capture remains fully operable via manual shutter with soft-assist feedback only
