## ADDED Requirements

### Requirement: Native Scan Capture uses corner-bracket framing only
The **native mobile** Capture screen SHALL frame the subject with four soft L-shaped corner brackets only. It SHALL NOT render a dashed circular (or rectangular) border ring, live pulse scale animation on a lock ring, or any chrome that implies subject tracking without a frame-processor pipeline.

#### Scenario: Corner brackets without dashed ring
- **WHEN** a user opens native Scan Capture
- **THEN** the viewfinder shows corner brackets as the sole geometric alignment guide and no dashed circular reticle border is visible

#### Scenario: Capture route naming
- **WHEN** the Scan tab opens or resets the capture stack
- **THEN** the root capture route is `Capture` (not `GuidedScan`) and review is `ScanReview`

## MODIFIED Requirements

### Requirement: Native Guided Scan basics capture loop
The **native mobile** Scan Capture screen SHALL present a live camera preview with soft corner-bracket framing, torch toggle (when hardware supports it), zoom controls, and a manual shutter that drives the Front→Back capture sequence. The capture camera SHALL NOT run soft-assist still sampling, Guided / Auto-Snap still sampling, on-green identify-during-preview, or live reticle shape morphing on the same `CameraView` session used for shutter capture. Capture screen modules SHALL NOT import `scan/assist/*` helpers.

#### Scenario: Manual shutter captures without competing stills
- **WHEN** a user taps the shutter on native Scan Capture
- **THEN** the client captures via a single `takePictureAsync` (or equivalent) without concurrent soft-assist or Guided still-analysis loops on that camera session

#### Scenario: Capture package isolation from assist helpers
- **WHEN** the Capture screen module is loaded
- **THEN** it does not import soft-assist, guided lock, preview analysis, or camera-metrics assist modules

#### Scenario: Intake receives coin shapeMode
- **WHEN** Front and Back captures complete on native Scan Capture
- **THEN** the client navigates to Scan Review with `shapeMode: coin` while still allowing the user to edit category on review

### Requirement: Fresh native Scan camera entry
The native app SHALL open a fresh Scan Capture Front (obverse) camera whenever the user selects the Scan tab or chooses “Scan Next” after a successful save from Scan Review, discarding any mid-flow reverse step or review screen left on the Scan stack.

#### Scenario: Scan tab always opens fresh Capture
- **WHEN** a user presses the Scan tab while Scan Review or a reverse capture step is on the Scan stack
- **THEN** the Scan nested stack resets to Capture at the Front step with a new session token

#### Scenario: Scan Next after save opens fresh Capture
- **WHEN** a user saves an item from Scan Review and taps Scan Next
- **THEN** navigation resets to Capture at the Front step rather than popping back to a prior reverse/review state
