## MODIFIED Requirements

### Requirement: Live alignment reticle and zoom controls
The system (PWA and native mobile clients) SHALL provide a live camera viewfinder with category-adaptive alignment reticles (circular for coins/rounds, 5:7 rounded rectangle for trading cards, vertical rectangle for slabs/bars, and wide rectangle for paper currency) and hardware zoom controls (1x, 2x, 3x presets and continuous zoom fallback).

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens with a centered circular reticle, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Selecting trading card reticle mode
- **WHEN** a user switches the reticle mode to Card or opens guided capture for a trading card
- **THEN** the live viewfinder renders a vertical rounded-rectangle reticle with approximately 5:7 (2.5" x 3.5") aspect ratio

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center

#### Scenario: Category-adaptive shape hints sent to intake
- **WHEN** photos are captured under circular (coin), card/slab (rect), or currency (note) reticle modes
- **THEN** the mobile client sends the specific `shape_hint` to the photo upload API with `remove_background=true` so server-side precision cutout activates automatically

### Requirement: Real-time framing, sharpness, and lighting guidance
The viewfinder SHALL analyze video frames client-side before capture and display live guidance pills for subject centering, focus sharpness, and lighting exposure.

#### Scenario: Camera detects blur or low light before shutter
- **WHEN** the live preview frame is excessively blurry or underexposed
- **THEN** the viewfinder displays a non-intrusive hint (e.g., "Hold steady — focus blurry" or "Move to brighter light") and highlights the reticle amber until quality improves

#### Scenario: Visual edge alignment verification
- **WHEN** the item is properly centered within the reticle
- **THEN** the reticle border transitions to a vibrant green indicator signaling optimal framing for high-precision background extraction
