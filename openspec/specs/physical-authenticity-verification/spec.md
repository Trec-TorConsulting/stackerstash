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
The system SHALL provide a physical measurement and Archimedes Specific Gravity calculator (`weight_dry / weight_wet`) comparing measured weight, diameter, thickness, and density against expected mint/alloy specifications and flagging out-of-tolerance variance.

#### Scenario: Detecting a tungsten-core or clad counterfeit via Specific Gravity
- **WHEN** a user enters `weight_dry = 31.10g` and `weight_wet = 3.50g` (SG `8.89`) for an item expecting `.999 Silver` (`10.49 g/cm³`)
- **THEN** the calculator flags `OUT OF TOLERANCE (-15.3%)` and records an `INCONCLUSIVE` / `FAIL` warning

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
The system SHALL expand `PING_FREQUENCIES_HZ` and `HIGH_RISK_COUNTERFEITS` in `authentication.py` to cover major 1 oz and fractional bullion coins (Gold Buffalo, Britannia, Libertad, Philharmonic, fractional Gold Eagles) and high-risk numismatic targets (Trade Dollars, Pre-1933 Gold, 1914-D/1922-Plain/1955-DDO cents, 1932-D/S quarters).

#### Scenario: Acoustic ping lookup for Gold Buffalo or Silver Britannia
- **WHEN** the verification service or UI queries `PING_FREQUENCIES_HZ` for a 1 oz American Gold Buffalo or 1 oz Silver Britannia
- **THEN** it returns the fundamental and harmonic frequencies (Hz), diameter, and tolerance percentage

#### Scenario: Counterfeit alert for Trade Dollar or Pre-1933 Gold
- **WHEN** an item matches a high-risk counterfeit target such as an 1877-CC Trade Dollar or Pre-1933 $2.50/$5/$20 Gold Eagle
- **THEN** the system surfaces the target's `risk_level`, `common_fakes`, and weight/diameter/die `diagnostics`
