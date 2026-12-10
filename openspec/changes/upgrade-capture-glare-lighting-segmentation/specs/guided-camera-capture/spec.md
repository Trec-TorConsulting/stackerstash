# Spec Delta

## ADDED Requirements

### Requirement: Specular hotspot glare gating before Auto-Snap
The guided camera on both PWA and native mobile SHALL evaluate contiguous specular highlight clusters inside the detected subject and SHALL withhold Auto-Snap while displaying directional glare guidance whenever localized glare exceeds safe bounds, without blocking the manual shutter.

#### Scenario: Localized specular hotspot on coin or slab blocks Auto-Snap
- **WHEN** a coin capsule or graded slab reflects a direct overhead light creating a contiguous clipped hotspot over the subject face
- **THEN** Auto-Snap withholds capture, the guide stays amber, and the viewfinder displays directional guidance recommending a slight tilt to reduce glare

#### Scenario: Distributed metallic luster does not false-trigger glare block
- **WHEN** a silver or gold coin exhibits bright distributed metallic highlights without a contiguous clipped hotspot obscuring the face
- **THEN** the glare gate passes and Auto-Snap proceeds normally once centering, sharpness, and steadiness pass

#### Scenario: Manual shutter overrides glare gate
- **WHEN** the glare gate is active on a reflective item and the user taps the manual shutter
- **THEN** the camera captures immediately and passes the image to review with post-capture glare evaluation

### Requirement: Smart low-light torch prompting, auto-torch assist, and selectable flash mode
The guided camera SHALL detect dim scenes using calibrated subject luminance with hysteresis, prominently prompt the user to enable the torch, support an optional Auto-Torch assist that prefers continuous torch over strobe flash and backs off if torch induces glare, and allow selectable still flash mode (`Off` default, `Auto`, `On`) on native clients.

#### Scenario: Dim scene highlights torch action
- **WHEN** subject luminance remains below the dim-light threshold across consecutive evaluation frames with torch off
- **THEN** the viewfinder displays an actionable low-light prompt and visually emphasizes the torch control until lighting improves or the user toggles torch

#### Scenario: Auto-Torch backs off when torch creates glare
- **WHEN** Auto-Torch turns on the continuous LED in a dim scene and the reflective subject immediately develops a severe specular hotspot
- **THEN** Auto-Torch turns the torch back off for that capture step and prompts the user to angle the item toward ambient light instead of oscillating

#### Scenario: Native still flash defaults to Off and is user-selectable
- **WHEN** a user opens native Scan Capture
- **THEN** still flash mode defaults to `Off` to prevent coin/slab glare, and the user may cycle flash mode to `Auto` or `On` for matte paper notes or cards

### Requirement: Web same-side duplicate capture protection
The PWA guided camera SHALL compare the captured Back (Reverse) image against the staged Front (Obverse) image within a bounded timeout and SHALL keep the user on the Back step with a flip prompt if both captures appear to show the same side, failing open if comparison times out.

#### Scenario: Duplicate front capture detected on Web Back step
- **WHEN** a user captures the Back photo in the PWA guided camera without flipping the item
- **THEN** the modal stays on the Back step, prompts the user to flip the item, and does not advance to review with two identical faces

#### Scenario: Slow comparison fails open on Web Back step
- **WHEN** the same-side comparison exceeds its timeout bound on a constrained device
- **THEN** the PWA accepts the Back capture and advances to review without blocking intake

### Requirement: On-device edge subject segmentation with chroma-aware geometric fallback
The guided camera SHALL support an on-device edge segmentation provider on native mobile and PWA to isolate foreground collectibles on busy, low-contrast, or reflective surfaces, and SHALL seamlessly fall back to a chroma-aware geometric detector whenever the edge model is unavailable, warming up, or exceeds its per-frame latency budget.

#### Scenario: Edge segmenter isolates collectible on busy surface
- **WHEN** a coin, slab, card, or note is placed on a patterned or low-contrast desk surface and on-device edge segmentation is available
- **THEN** the viewfinder derives the subject bounding box and shape classification from the segmentation mask within the frame latency budget

#### Scenario: Deterministic fallback when edge model is unavailable
- **WHEN** the device lacks hardware acceleration, is running in a simulator, or the edge segmenter exceeds its latency budget
- **THEN** the viewfinder transparently falls back to the chroma-aware geometric detector without interrupting live tracking or capture

## MODIFIED Requirements

### Requirement: Capture-time glare and clipped-edge warnings
The guided camera and intake staging flow on both PWA and native mobile SHALL evaluate captured or staged frames for localized specular glare over the subject and clipped subject edges, surfacing a clear non-blocking warning and retake prompt when detected.

#### Scenario: Heavy glare detected on a captured or staged photo
- **WHEN** a user captures or stages a photo with severe specular glare obscuring the coin, capsule, or slab surface on PWA or native Scan Review
- **THEN** the UI displays a glare warning badge/banner on the staged photo recommending a retake with angled lighting, while still allowing the user to proceed if desired

#### Scenario: Clipped subject detected on a captured or staged photo
- **WHEN** auto-crop analysis detects that the subject is clipped against the frame border
- **THEN** the UI keeps the original frame uncropped and displays a concise framing hint ("Subject near edge — reframe for full border") so the user can retake before saving

### Requirement: Mobile-optimized client upload encoding and dimension cap
The client capture, auto-crop, and upload normalization pipeline SHALL cap output dimensions at `2048` pixels on the longest edge without upscaling smaller photos and encode uploads at `0.83–0.92` quality (using `image/webp` when supported by the browser canvas, with `image/jpeg` fallback).

#### Scenario: Guided camera capture produces compact upload
- **WHEN** the guided camera captures a frame on PWA or native mobile
- **THEN** the resulting upload file is bounded to at most `2048` pixels on its longest edge without upscaling and encoded within the configured quality range

#### Scenario: Client auto-crop respects mobile dimension and quality bounds
- **WHEN** client-side auto-crop crops a high-resolution photo from the camera or file picker
- **THEN** the cropped output is capped at `2048` pixels on its longest edge and encoded within the configured quality range

#### Scenario: Upload normalization compresses medium-sized picker photos
- **WHEN** a user selects a JPEG, PNG, or WebP photo larger than `350,000` bytes
- **THEN** the client normalizes and compresses it to at most `2048` pixels before upload
