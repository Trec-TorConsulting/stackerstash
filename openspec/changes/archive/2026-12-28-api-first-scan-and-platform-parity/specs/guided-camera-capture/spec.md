# guided-camera-capture Spec Delta

## MODIFIED Requirements

### Requirement: Live alignment reticle and zoom controls
The system (Web PWA, iOS Native, and Android Native) SHALL provide a zero-friction live camera viewfinder that opens by default in **Auto-Detect** mode with **Auto-Snap ON** and hardware/digital zoom controls (`1x`, `1.5x`, `2x`, `3x`). All platforms SHALL use tracking corner brackets that follow the detected subject (circle, card, slab, bar, or note) with a centered fallback search guide when no subject is detected, SHALL NOT force a locked circular coin reticle on open, and SHALL capture the full unclipped sensor frame (typically `4:3`) rather than pre-cropping to `1:1`, `3:4`, or `16:9` inside the client. Auto-zoom SHALL smoothly ease a too-small subject toward `2x` where supported by the device camera, and users MAY optionally override reticle mode or zoom manually. Torch and step controls SHALL remain tappable when supported by hardware.

#### Scenario: Opening guided camera for a coin
- **WHEN** a user selects "Take Photo" or "Guided Scan" for a coin
- **THEN** the live viewfinder opens in Auto-Detect mode with tracking brackets, zoom slider/presets, and torch toggle (when supported by device hardware)

#### Scenario: Native tracking reticle without mode pills
- **WHEN** a user opens native Scan Capture with no subject
- **THEN** framing shows centered corner brackets (no dashed ring), no Coin / Note / Slab / Card shape-mode pills appear, and torch / step badge controls remain tappable

#### Scenario: Native brackets follow the subject
- **WHEN** the frame stream detects a collectible while the user holds the phone still
- **THEN** the corner brackets move to the detected subject (tracking guide) instead of requiring the user to walk the phone until the item sits in a fixed center box

#### Scenario: Too-small card or note auto-zooms
- **WHEN** native Scan Capture sees a centered or mildly off-center card or note that fills too little of the frame
- **THEN** the camera eases toward 2x on its own so the user does not need to move closer

#### Scenario: Opening guided camera defaults to Auto-Detect and Auto-Snap ON across platforms
- **WHEN** a user opens Guided Scan on Web PWA, iOS Native, or Android Native
- **THEN** the viewfinder starts in Auto-Detect mode with Auto-Snap enabled, shows tracking corner brackets without forcing a circular coin lock, and leaves torch, zoom, and manual shutter controls accessible

#### Scenario: Full-frame capture preserves subject borders
- **WHEN** a user captures a coin, slab, bar, card, or note in Guided Scan on Web PWA, iOS Native, or Android Native
- **THEN** the client captures the full unclipped camera frame without browser-side `1:1`, `3:4`, or `16:9` hard-cropping so backend isolation receives the complete subject border

#### Scenario: User switches zoom level in viewfinder
- **WHEN** a user taps the 2x zoom button in the viewfinder
- **THEN** the camera viewfinder applies 2x zoom smoothly without shifting reticle center, and automatic zoom stays off for the rest of that side (Front or Back)

#### Scenario: Native back capture starts at 1x
- **WHEN** native Scan Capture finishes the front photo and advances to the back
- **THEN** optical zoom resets to 1x, a manual zoom pin from the front does not carry over, and auto-zoom may step in again on the back the same way it does on the front

#### Scenario: Back capture resets zoom to 1x
- **WHEN** Guided Scan completes the front photo and advances to the back
- **THEN** zoom resets to `1x`, any manual zoom pin from the front is cleared, and auto-zoom may step in again on the back

#### Scenario: Native green lock on the back takes the photo
- **WHEN** Auto-Snap is on and the back guide completes lock after the post-front flip pause
- **THEN** the app takes the still without another focus-lock wait, without requiring the live shape label to rematch the front, and without holding the shutter for a same-side compare longer than a short bound (the compare fails open)

#### Scenario: Camera zooms in for a small or soft coin
- **WHEN** native Scan Capture sees a centered near-square (coin-like) item that is too small, or still soft while it does not fill the frame
- **THEN** the camera eases from 1x toward 2x on its own, highlights that zoom pill, and does not require the user to tap 2x

#### Scenario: Soft notes and cards do not soft-zoom
- **WHEN** native Scan Capture sees a centered wide note or tall card that is soft but not too small and not clipped
- **THEN** the camera holds the current optical zoom (soft-only zoom is coin-shaped only) so 1x↔2x does not clip the long edge

#### Scenario: Camera zooms back out when the item no longer fits
- **WHEN** automatic zoom is active and the detected item is cut off by the frame
- **THEN** the camera eases back toward 1x so the whole item stays inside the brackets

#### Scenario: A close soft item does not zoom out
- **WHEN** a centered item already fills the brackets and the face is still soft
- **THEN** the camera holds its zoom, does not capture, and tells the user to move back

#### Scenario: Category-adaptive shape hints sent to intake
- **WHEN** photos are captured under circular (coin), card/slab (rect/slab), bar (bar), or currency (note) geometries
- **THEN** the client sends the specific `shape_hint` to the photo upload API with `remove_background=true` and `clean_cutout=true` so server-side precision cutout activates automatically

### Requirement: Reliable Auto-Snap for shiny collectibles
On Web PWA, iOS Native, and Android Native guided cameras, Auto-Snap SHALL use the shared subject-aware `guidedLock` state machine rather than a blind timer or short tick counter. Lock progress SHALL advance only while a subject is detected, shape-compatible, centered within `0.28` normalized radius of frame center (`cx/cy` within `0.24..0.76`, edge cutoff margin `0.03`, centered inset `0.34..0.66`), sharp inside the subject's inset core (`coreEdge`, preventing textured desk mats from masking blurry coins), free of fingers/hands reaching into the frame (`handInFrame`), steady across consecutive frames, and free of severe underexposure or localized specular glare. After the front photo, Auto-Snap SHALL wait **4.0 seconds** before arming the back step, lock the front shape across the flip, and require full lock completion on the back before firing. Auto-Snap SHALL be ON by default and toggleable off without disabling the manual shutter.

#### Scenario: Steady locked item triggers Auto-Snap (PWA)
- **WHEN** Auto-Snap is enabled and a collectible remains detected, shape-locked, centered, sharp, and steady across the lock window without severe glare
- **THEN** the camera automatically captures the frame without requiring a manual shutter press

#### Scenario: Timer alone does not fire shutter
- **WHEN** Auto-Snap is enabled but no collectible is detected or lock gates fail
- **THEN** the shutter does not fire solely because wall-clock time elapsed

#### Scenario: Single-tick metric flicker during lock
- **WHEN** Auto-Snap lock progress is advancing and a single evaluation tick briefly drops steadiness or sharpness
- **THEN** lock progress pauses or steps back gracefully rather than immediately resetting to zero

#### Scenario: Subject motion resets lock
- **WHEN** the detected subject moves substantially between evaluation ticks or leaves the frame while Auto-Snap is enabled
- **THEN** lock progress decays or resets and auto-capture is withheld until the subject is re-acquired and steadied

#### Scenario: Off-center corner subject or textured mat glare never fires Auto-Snap
- **WHEN** a collectible sits in a frame corner or a blurry coin rests on a high-contrast carbon-fiber desk mat on Web PWA, iOS, or Android
- **THEN** Auto-Snap withholds capture, keeps the guide amber, and displays actionable guidance ("Center the item in the frame" or "Hold steady — sharpening")

#### Scenario: Back capture enforces 4-second flip window and full lock completion
- **WHEN** Auto-Snap captures the Front photo on Web PWA, iOS Native, or Android Native
- **THEN** Auto-Snap waits 4.0 seconds before arming the Back step, preserves the front shape lock during the flip, and waits for full lock completion before auto-capturing the Back photo

#### Scenario: Native Expo CameraView has no Guided still autosnap
- **WHEN** a user opens native Scan Capture
- **THEN** Auto-Snap is driven by the frame stream and no still-sample loop fires the shutter

#### Scenario: Native auto-snap can be turned off
- **WHEN** a user turns Auto-Snap off on native Scan Capture
- **THEN** no automatic capture occurs and the manual shutter still captures

#### Scenario: Native back photo waits for the flip
- **WHEN** native Auto-Snap captures the front photo
- **THEN** Auto-Snap waits about four seconds, ignores the turning item and any hand in the frame, and only captures the back after the same kind of subject has been held steady

#### Scenario: Fingers in the frame block the shutter
- **WHEN** a hand or fingers reach into the frame while the item is centered
- **THEN** Auto-Snap does not capture, and the guide tells the user to move their fingers out of the frame

#### Scenario: Back photo must differ from the front
- **WHEN** the back photo matches the front photo
- **THEN** the client stays on the back step, tells the user to flip the item, and does not open Review with two copies of the same side

## REMOVED Requirements

### Requirement: Preview-only client auto-crop with server-authoritative upload
**Reason**: Replaced by backend-only image processing (`Server-only image processing on intake`) to eliminate preview-vs-saved mismatches, client/server crop drift, and mobile browser memory overhead.
**Migration**: Remove `autoCrop.ts` staging crop and `harmonizeCropPair` from intake flows; display unclipped full-frame previews and upload with `auto_crop=true`, `clean_cutout=true`, `remove_background=true`, and `shape_hint`.

## ADDED Requirements

### Requirement: Server-only image processing on intake
Clients (Web PWA, iOS Native, and Android Native) SHALL display normalized full-frame previews during intake without running destructive client-side automatic cropping (`autoCrop.ts` or `harmonizeCropPair`). Uploads SHALL send `auto_crop=true`, `clean_cutout=true`, `remove_background=true`, and the resolved `shape_hint` so the backend produces the single authoritative vault image across all platforms. Clients SHALL send `auto_crop=false` and `clean_cutout=false` only when the user explicitly confirms a manual crop/rotate adjustment.

#### Scenario: Intake staging previews full frame and delegates cutout to backend
- **WHEN** a user captures or uploads item photos on Web PWA, iOS Native, or Android Native without manual crop edits
- **THEN** the staging UI displays the unclipped full-frame preview and uploads it to the backend with `auto_crop=true`, `clean_cutout=true`, `remove_background=true`, and `shape_hint`

#### Scenario: Manual crop adjustment overrides backend auto-crop
- **WHEN** a user opens the manual crop/rotate editor on a staged photo and confirms custom framing
- **THEN** the client displays the user-framed preview and uploads it with `auto_crop=false` and `clean_cutout=false`

### Requirement: Live slab barcode and QR detection across platforms
Guided Scan on Web PWA, iOS Native, and Android Native SHALL continuously inspect live frames for slab QR codes and linear barcodes (`qr`, `code-128`, `code-39`, `data-matrix`, `pdf-417`, `ean-13`, `upc-e`). Web PWA SHALL use the native `BarcodeDetector` API when available and lazily fall back to a lightweight JS decoder on Safari/WebKit without blocking the main thread. Detected codes SHALL resolve through `POST /api/v1/vision/parse-code` and pre-fill cert metadata on review.

#### Scenario: Chrome/Android/iOS detects slab barcode during capture
- **WHEN** a user holds a graded slab barcode or QR code in front of the Guided Scan camera
- **THEN** the client detects the code without blocking capture, resolves canonical cert fields via the backend parser, and pre-fills grading service and cert number on the review step

#### Scenario: Safari/WebKit uses lazy fallback decoder
- **WHEN** a user runs Web PWA Guided Scan on Safari or another browser without `BarcodeDetector`
- **THEN** a lightweight JS decoder scans downsampled analysis frames lazily and pre-fills cert metadata when a valid code is found

### Requirement: Zero-friction post-save Scan Next loop
After successfully saving a scanned item on Web PWA, iOS Native, or Android Native, the client SHALL offer an immediate one-tap **Save & Scan Next** (or **Scan Next**) action that clears staged state and returns directly to a fresh Front Guided Scan camera view.

#### Scenario: Collector scans multiple items sequentially on Web PWA
- **WHEN** a user clicks **Save & Scan Next** after reviewing a scanned item on `/scan`
- **THEN** the item saves, staged photos and form fields reset cleanly, and the live Guided Scan modal opens immediately at Step 1 (Front)

### Requirement: Overhead camera level assist (progressive enhancement)
On mobile/tablet devices with orientation sensors, Guided Scan SHALL display a subtle overhead level indicator (using native accelerometer on iOS/Android and `DeviceOrientationEvent` on mobile browsers). Desktop browsers or denied sensor permissions SHALL omit the indicator cleanly without blocking capture.

#### Scenario: Mobile device displays tilt guidance
- **WHEN** a user holds an iPhone, Android device, or tablet above a collectible
- **THEN** the viewfinder displays a subtle level bubble that highlights when held nearly parallel to the surface

#### Scenario: Desktop browser omits level indicator
- **WHEN** a user opens Web PWA Guided Scan on a desktop webcam without orientation sensors
- **THEN** no broken indicator or permission error appears and capture proceeds normally
