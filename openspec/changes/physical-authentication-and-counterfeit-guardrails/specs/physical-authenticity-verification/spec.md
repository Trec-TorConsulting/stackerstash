# Spec Delta

## MODIFIED Requirements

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

## ADDED Requirements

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
