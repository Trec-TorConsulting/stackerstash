# physical-authenticity-verification Specification

## Purpose
Captures acoustic ping, specific gravity, and hardware verification provenance with a PHYSICALLY VERIFIED item badge.

## Requirements

### Requirement: Client-side FFT acoustic ping verifier
The system SHALL provide an offline-capable Web Audio FFT acoustic ping verifier that samples microphone audio, extracts dominant resonance peaks, and compares them against seeded alloy frequency profiles (`ASE`, `AGE`, `Buffalo`, `Maple`, `Krugerrand`, `Morgan/Peace`, `90% Silver`, `Sovereign`, `Panda`).

#### Scenario: Verifying an American Silver Eagle via acoustic ping
- **WHEN** a user selects `1 oz American Silver Eagle` in the Verification Lab, taps **Listen**, and pings the coin
- **THEN** the client computes the FFT spectrum locally, highlights matched resonance peaks within tolerance, and displays a `PASS` result

### Requirement: Weight, diameter, thickness, and Specific Gravity calculator
The system SHALL compute Specific Gravity using either `TARED_WATER_CUP` (`dry_weight_g / water_displaced_g`, default with tare guidance) or `SUSPENDED_WEIGHT` (`dry_weight_g / (dry_weight_g - submerged_weight_g)`), SHALL validate measurements, edge/reed count, and magnetic response against the item's catalog specs and tolerances offline and free for all tiers.

#### Scenario: Detecting a tungsten-core or clad counterfeit via Specific Gravity
- **WHEN** a user enters `weight_dry = 31.10g` and `weight_wet = 3.50g` (SG `8.89`) for an item expecting `.999 Silver` (`10.49 g/cm³`)
- **THEN** the calculator flags `OUT OF TOLERANCE (-15.3%)` and records an `INCONCLUSIVE` / `FAIL` warning

#### Scenario: Pocket-scale tared water cup SG calculation passes for genuine silver eagle
- **WHEN** a user selects `TARED_WATER_CUP` and enters `dry_weight_g = 31.10` and `water_displaced_g = 2.96` for an American Silver Eagle
- **THEN** the calculator computes `SG = 10.5068`, compares against `10.49`, and evaluates the check as `PASSED`

#### Scenario: Magnetic response flags plated counterfeit immediately
- **WHEN** a user logs `magnetic_response = STRONGLY_MAGNETIC` on a coin whose catalog spec expects `NON_MAGNETIC` (such as a Morgan Dollar or American Silver Eagle)
- **THEN** the evaluator marks overall status `FAILED` with a clear counterfeit alert

#### Scenario: 2016+ Chinese Silver Panda uses 30.00g metric weight
- **WHEN** a user verifies a `2020 Chinese Silver Panda`
- **THEN** the expected weight target is `30.00 g` (not `31.103 g`)

### Requirement: Web Bluetooth precision scale capture
On browsers supporting Web Bluetooth (`navigator.bluetooth`), the system SHALL allow pairing a compatible BLE precision scale to stream live gram weights directly into intake or verification forms, with manual entry fallback on unsupported browsers.

#### Scenario: Capturing weight from a paired BLE scale
- **WHEN** a user clicks **Read Scale** in Chrome with a paired BLE scale holding a `31.12g` round
- **THEN** the UI populates `31.12` grams into the verification weight field and checks tolerance against mint spec

### Requirement: Sigma Metalytics, XRF, and physical verification provenance logs
The system SHALL allow Plus+ users to save `PhysicalVerificationLog` records (`ACOUSTIC_PING`, `CALIPER_SG`, `SIGMA_PMV`, `XRF`) with device model, sensor/wand, readings, and optional screen photo, displaying a `PHYSICALLY VERIFIED` badge on passing items.

#### Scenario: Logging a Sigma Metalytics PMV verification on a gold bar
- **WHEN** a user logs a `SIGMA_PMV` test (`Investor`, `Small Wand`, `PASS`) with a screen photo on a 1 oz Gold Bar
- **THEN** the system persists the provenance log and displays a `PHYSICALLY VERIFIED` badge on the item's detail and collection card

### Requirement: Production document policy allows the acoustic ping
The Verification Lab Listen action SHALL be able to call `navigator.mediaDevices.getUserMedia({ audio: true })` on the production origin. The frontend document `Permissions-Policy` SHALL include `microphone=(self)`. A failure to obtain the microphone SHALL show the existing error toast and SHALL NOT mark the item physically verified.

#### Scenario: Listen is not blocked by the document policy
- **WHEN** a signed-in user on the production origin taps Listen in Verification Lab and grants the microphone
- **THEN** the page is not rejected by `Permissions-Policy` before the browser permission prompt

#### Scenario: Denied microphone does not verify the item
- **WHEN** the user denies the microphone or the call fails
- **THEN** the UI shows an error and does not write a passing acoustic verification

### Requirement: Expanded acoustic ping and high-risk counterfeit diagnostic registry
The system SHALL expose one canonical multi-mode flexural resonance table `(f1_hz, f2_hz, f3_hz)` shared across backend, Web PWA, and Native Mobile (reconciling divergent tables and shifted Part 7 rows), paired with inline key-date counterfeit diagnostic cards.

#### Scenario: Acoustic ping lookup for Gold Buffalo or Silver Britannia
- **WHEN** the verification service or UI queries `PING_FREQUENCIES_HZ` for a 1 oz American Gold Buffalo or 1 oz Silver Britannia
- **THEN** it returns the fundamental and harmonic frequencies (Hz), diameter, and tolerance percentage

#### Scenario: Counterfeit alert for Trade Dollar or Pre-1933 Gold
- **WHEN** an item matches a high-risk counterfeit target such as an 1877-CC Trade Dollar or Pre-1933 $2.50/$5/$20 Gold Eagle
- **THEN** the system surfaces the target's `risk_level`, `common_fakes`, and weight/diameter/die `diagnostics`

#### Scenario: Single source of truth for Morgan Dollar ping modes
- **WHEN** backend, Web, or Mobile fetches acoustic ping reference targets for a Morgan Silver Dollar
- **THEN** all three return the exact same canonical `(f1_hz, f2_hz, f3_hz)` and `tolerance_pct` values from the unified corpus table

#### Scenario: Key-date counterfeit card shows die diagnostics inline
- **WHEN** a user opens an `1893-S Morgan Dollar`, `1909-S VDB`, or `1916-D Mercury Dime` on Web or Mobile
- **THEN** the item displays known genuine mintmark placement and die diagnostic checkpoints inline (not just a one-line risk banner)

### Requirement: Server-side deterministic tolerance evaluation and atomic summary sync
`POST /api/v1/catalog/items/{item_id}/verifications` SHALL evaluate submitted physical measurements server-side against catalog tolerances, persist `evaluated_tolerance_details` on `PhysicalVerificationLog`, and atomically update the parent `CollectionItem`'s authentication summary fields without paywalling core counterfeit safety checks.

#### Scenario: Server overrides optimistic client pass flag when weight is out of spec
- **WHEN** a client submits `passed = true` with `measured_weight_g = 22.10` for a Morgan Dollar (expected `26.73 g`)
- **THEN** the server evaluates the tolerance as `FAILED`, persists `passed = false` and `evaluated_tolerance_details`, and sets `CollectionItem.physical_auth_status = FAILED`

#### Scenario: VerificationLog indexes support fast lookup
- **WHEN** database migrations are applied
- **THEN** `PhysicalVerificationLog` has indexes on `(item, passed)` and `(workspace, -created_at)`

### Requirement: Reference tone playback and phased Mobile Verification Lab
The system SHALL provide Web and Mobile reference target tone playback for verified acoustic ping modes, Mobile Phase 1 support for SG, caliper/weight/thickness/reed/magnet checks, server-verified logs, and counterfeit diagnostic cards, and Mobile Phase 2 native PCM FFT microphone ping capture.

#### Scenario: Mobile user runs SG and caliper check offline
- **WHEN** a collector on iOS or Android opens the Verification Lab on an item without network connectivity
- **THEN** they can run the dual-mode SG calculator, tolerance check, magnetic test, reference tone playback, and view genuine die diagnostics locally, queueing the log for sync when online

### Requirement: Expanded Acoustic Ping Reference Profiles
`backend/apps/catalog/reference_data/authentication.py` SHALL provide physical weight, diameter, thickness, specific gravity, and acoustic ping Hz target profiles for major sovereign gold, silver, and platinum bullion coins and rounds.

#### Scenario: Physical auth lookup returns acoustic ping frequency
- **WHEN** `get_physical_profile_for_item()` is called for a major sovereign bullion coin or round
- **THEN** it returns physical tolerance specs along with `f1_hz` resonant frequency target
