# Spec Delta

## ADDED Requirements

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

## REMOVED Requirements

### Requirement: Client-side FFT acoustic ping verifier
**Reason**: It scores against unsourced profiles.

**Migration**: Capture code stays dormant. See "Acoustic scoring requires a measured profile".

### Requirement: Expanded acoustic ping and high-risk counterfeit diagnostic registry
**Reason**: Its frequency table is unsourced.

**Migration**: See "One shared table of measured acoustic profiles" and "Counterfeit diagnostics remain available".

### Requirement: Reference tone playback and phased Mobile Verification Lab
**Reason**: It requires tone playback for unverified targets.

**Migration**: See "Mobile Verification Lab works offline".

### Requirement: Expanded Acoustic Ping Reference Profiles
**Reason**: It requires a frequency target on every profile.

**Migration**: Physical profiles continue without frequency targets.
