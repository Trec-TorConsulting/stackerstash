# physical-authenticity-verification Specification

## Purpose
Captures acoustic ping, specific gravity, and hardware verification provenance with a PHYSICALLY VERIFIED item badge.

## Requirements

### Requirement: Acoustic scoring requires a measured profile
The system SHALL score an acoustic ping only against a profile that records a measurement source, the exact issue and size it covers, and a measured tolerance. Without such a profile the reading SHALL be stored as unscored and SHALL NOT affect the verdict.

#### Scenario: No measured profile
- **WHEN** a user submits a ping reading for an American Silver Eagle and no measured profile exists
- **THEN** the reading is stored as unscored and the verdict ignores it

#### Scenario: Measured profile
- **WHEN** a measured profile exists for that issue and size
- **THEN** the server scores the reading against its frequencies and tolerance

### Requirement: Clients hide unavailable acoustic targets
Web and mobile clients SHALL hide ping targets, reference tone playback and ping verdicts for items without a measured profile, and SHALL explain that acoustic scoring is unavailable.

#### Scenario: Verification Lab without profile
- **WHEN** a user opens the Verification Lab for an item with no measured profile
- **THEN** no target frequency or reference tone is shown and the other checks remain usable

### Requirement: One shared table of measured acoustic profiles
Backend, web and mobile SHALL read measured acoustic profiles from the same published table.

#### Scenario: Consistent targets
- **WHEN** a measured profile is published
- **THEN** backend, web and mobile return identical frequencies and tolerance

### Requirement: Reed scoring requires a sourced count
The system SHALL score a reed count only when the expected count or range is sourced for the exact issue. Otherwise the count SHALL be recorded as informational.

#### Scenario: Unsourced count
- **WHEN** a user enters 160 reeds for a Krugerrand whose expected count is unsourced
- **THEN** the check is informational and the verdict is unaffected

#### Scenario: Sourced count
- **WHEN** a sourced count exists and the measured count differs
- **THEN** the check reports the mismatch

### Requirement: No evaluated checks means inconclusive
A verification submission in which no check was evaluated SHALL be recorded as inconclusive and SHALL NOT mark the item verified, whatever pass flag the client sent. Manually attested instrument results from supported devices SHALL keep their existing behavior.

#### Scenario: Empty submission
- **WHEN** a client submits `passed = true` with no evaluable measurement for a calculated check
- **THEN** the result is inconclusive and the item is not marked verified

#### Scenario: Instrument attestation
- **WHEN** a user logs a passing Sigma Metalytics result
- **THEN** the existing attestation behavior applies

### Requirement: Earlier verdicts are re-evaluated
Stored verification logs that used unsourced ping or reed targets SHALL be re-evaluated without those checks, and each affected item's verification summary SHALL be recomputed. Original readings SHALL be kept.

#### Scenario: Ping-only pass
- **WHEN** an item was verified solely by an unsourced ping check
- **THEN** the item returns to unverified and the original reading remains in the log

#### Scenario: Mixed log
- **WHEN** a log has a passing weight check and a failing unsourced ping check
- **THEN** the recomputed verdict reflects only the weight check

### Requirement: Counterfeit diagnostics remain available
The system SHALL continue to surface high-risk counterfeit diagnostics with risk level, common fakes and weight, diameter and die checkpoints on web and mobile.

#### Scenario: Key-date diagnostics
- **WHEN** a user opens an 1893-S Morgan dollar, 1909-S VDB cent or 1916-D Mercury dime
- **THEN** genuine mint mark placement and die diagnostics are shown inline

#### Scenario: High-risk target
- **WHEN** an item matches a target such as an 1877-CC Trade dollar
- **THEN** the risk level, common fakes and diagnostics are returned

### Requirement: Mobile Verification Lab works offline
The mobile Verification Lab SHALL support specific gravity, caliper, weight, thickness and magnet checks and counterfeit diagnostics offline, and SHALL queue logs for server evaluation.

#### Scenario: Offline check
- **WHEN** a collector runs a specific gravity and caliper check without connectivity
- **THEN** the check runs locally and the log is queued for sync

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

### Requirement: Server-side deterministic tolerance evaluation and atomic summary sync
`POST /api/v1/catalog/items/{item_id}/verifications` SHALL evaluate submitted physical measurements server-side against catalog tolerances, persist `evaluated_tolerance_details` on `PhysicalVerificationLog`, and atomically update the parent `CollectionItem`'s authentication summary fields without paywalling core counterfeit safety checks.

#### Scenario: Server overrides optimistic client pass flag when weight is out of spec
- **WHEN** a client submits `passed = true` with `measured_weight_g = 22.10` for a Morgan Dollar (expected `26.73 g`)
- **THEN** the server evaluates the tolerance as `FAILED`, persists `passed = false` and `evaluated_tolerance_details`, and sets `CollectionItem.physical_auth_status = FAILED`

#### Scenario: VerificationLog indexes support fast lookup
- **WHEN** database migrations are applied
- **THEN** `PhysicalVerificationLog` has indexes on `(item, passed)` and `(workspace, -created_at)`
