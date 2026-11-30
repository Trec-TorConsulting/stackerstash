# Spec Delta: native-mobile-client

## MODIFIED Requirements

### Requirement: Native Camera Viewfinder with Real-Time Subject Detection
The mobile client SHALL provide a full-screen native camera viewfinder utilizing hardware camera streams to detect collectible items (coins, slabs, banknotes, goldbacks, and trading cards) in real time from a top-down perspective, display an adaptive geometric reticle, provide hardware zoom controls (1x, 2x, 3x presets and pinch-to-zoom), torch toggle, and show a thumbnail preview of the obverse capture during reverse capture.

#### Scenario: Viewfinder detects circular coin
- **WHEN** the user points the camera top-down at a round coin or medallion
- **THEN** the native viewfinder identifies the circular contour, locks an animated green bounding ring to the coin, and displays live sharpness and centering guidance.

#### Scenario: Viewfinder detects elongated banknote or goldback
- **WHEN** the user points the camera top-down at an elongated currency note or goldback
- **THEN** the native viewfinder adjusts the bounding reticle to match the item's elongated aspect ratio and guides user alignment.

#### Scenario: User toggles camera hardware zoom preset
- **WHEN** the user taps the 2x or 3x zoom pill on the live viewfinder
- **THEN** the camera stream adjusts its optical/digital zoom factor immediately while maintaining reticle alignment.

#### Scenario: Capturing reverse with obverse reference thumbnail
- **WHEN** the user completes the obverse capture and proceeds to the reverse step
- **THEN** the viewfinder renders a thumbnail preview of the captured obverse photo in an unobtrusive corner pill.

### Requirement: Guided Two-Sided Intake and Auto-Crop
The mobile client intake flow SHALL prompt sequentially for obverse (front) followed by reverse (back) captures, apply client-side dimension capping (max 1600px on the longest edge at 0.82–0.84 compression quality), support 90-degree photo rotation and non-destructive preview cropping, support detailed numismatic metadata fields (including graded slab certifications and valuations), and upload normalized images to the backend ingestion endpoint.

#### Scenario: Two-sided capture sequence completes
- **WHEN** the user completes the front capture of a coin
- **THEN** the intake screen displays a preview thumbnail and prompts the user to flip the item and capture the reverse face.

#### Scenario: User rotates captured photo in staging review
- **WHEN** the user taps the 90-degree rotate button on the staged photo preview
- **THEN** the photo rotates in 90-degree increments and preserves the rotated orientation for identification and upload.

#### Scenario: User catalogs graded slab item
- **WHEN** the user inspects an item in intake review and selects the slab/graded option
- **THEN** the form presents fields for grading service (PCGS, NGC, PMG, ANACS, CAC), grade value, and certificate number.

#### Scenario: AI identification provides candidate choices
- **WHEN** AI smart identification returns multiple matched candidates
- **THEN** the review screen displays an interactive candidate selector sheet allowing the user to tap and apply their preferred candidate without modal alert blocking.

## ADDED Requirements

### Requirement: Resilient Photo Upload and Staged Intake Recovery
The mobile client SHALL handle photo upload network failures gracefully by preserving the item's entered metadata and staged photo files, surfacing an inline retry action without creating orphan records or forcing the user to re-enter data.

#### Scenario: Photo upload fails due to network disruption
- **WHEN** item creation succeeds or photo upload encounters a network drop or timeout
- **THEN** the review screen displays a non-blocking retry banner indicating which photo failed and allows retrying the upload directly.

### Requirement: Photo Library Import Alternative
The mobile client SHALL allow users to import multiple photos directly from the device photo library, automatically assigning Obverse and Reverse when two images are selected, and providing clear assignment or reordering controls if one, multiple, or ambiguous images are selected.

#### Scenario: User selects two photos from photo library
- **WHEN** the user opens the photo picker and selects two images
- **THEN** the client stages the first as Obverse and second as Reverse, normalizes their dimensions, and navigates to the review screen with reorder controls.

#### Scenario: User selects one photo from photo library
- **WHEN** the user selects a single image from the photo library
- **THEN** the client stages it as Obverse and prompts the user to add a Reverse photo or proceed with single-sided intake.
