# Spec Delta

## ADDED Requirements

### Requirement: Soft-assist readiness without Guided mode
On Native and PWA viewfinders, the system SHALL evaluate subject presence, centering, sharpness, and lighting continuously (or via frequent still samples on PWA) and signal soft-assist readiness with a green reticle and haptic pulse when gates pass, while leaving the shutter under manual user control. Soft-assist SHALL NOT require Guided / Auto-Snap to be enabled.

#### Scenario: Green and haptic on good framing
- **WHEN** a collectible is detected, centered in the reticle, acceptably sharp, and adequately lit
- **THEN** the reticle transitions to green and the client fires a single haptic pulse (when hardware supports haptics) without capturing a photo

#### Scenario: Manual shutter always available
- **WHEN** soft-assist is green or not green
- **THEN** the user can still press the shutter to capture immediately

#### Scenario: Soft-assist without Guided toggle
- **WHEN** Guided / Auto-Snap is off or unavailable
- **THEN** soft-assist green/haptic still operates from the same readiness gates

#### Scenario: PWA still-frame sampling
- **WHEN** the PWA cannot sustain continuous video analysis at native quality
- **THEN** the PWA SHALL sample still frames often enough to drive soft-assist with the same green/haptic contracts, documenting any cadence difference as a camera limitation only

### Requirement: On-green identification trigger
When soft-assist readiness has been sustained for a short steady window, the client SHALL capture a downscaled still and invoke Vision identification for piece-level candidates, display a non-blocking candidate chip in the viewfinder, and MUST NOT block or replace the manual shutter.

#### Scenario: Steady green triggers identify
- **WHEN** soft-assist remains green for the configured steady window
- **THEN** the client sends a downscaled still to identify and shows the top candidate label when confidence warrants

#### Scenario: Identify failure does not block capture
- **WHEN** on-green identify fails or returns low confidence
- **THEN** the viewfinder remains usable and the shutter continues to work

### Requirement: Guided Auto-Snap perfection deferred
This change SHALL NOT require fixing or expanding Guided / Auto-Snap lock behavior beyond preserving existing documented behavior; soft-assist and on-green ID are the capture UX priorities.

#### Scenario: Autosnap not required for soft-assist
- **WHEN** product acceptance tests for this change are run
- **THEN** soft-assist and on-green ID are required, and Guided Auto-Snap lock perfection is explicitly out of scope
