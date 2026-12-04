## MODIFIED Requirements

### Requirement: Native soft-assist parity with PWA contracts
The **PWA** guided camera SHALL keep soft-assist readiness contracts (green reticle, haptic on ready, on-green identify). The **current native Expo CameraView Scan Capture** SHALL NOT implement soft-assist via competing still sampling; framing chrome is corner brackets only until a frame-processor pipeline exists. Manual shutter remains the sole capture trigger on native Capture.

#### Scenario: Native Capture skips soft-assist still loops
- **WHEN** a user opens native Scan Capture without a frame-processor pipeline
- **THEN** the client does not run soft-assist still sampling on the capture camera and does not present a dashed lock ring

#### Scenario: Manual capture remains primary
- **WHEN** the user is on native Scan Capture
- **THEN** capture remains fully operable via manual shutter (and library import) without requiring soft-assist feedback
