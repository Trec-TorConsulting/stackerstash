# Design: Acoustic Ping FFT & Physical Verification Lab

## Context

`numismatic-specs-enrichment` already stores `gross_weight_grams`, `diameter_mm`, `thickness_mm`, and `composition`, and `platform-readiness-and-ux-polish` supports PWA offline caching. Running acoustic FFT locally in the browser (`AudioContext` + `AnalyserNode`) guarantees zero-latency offline operation at coin shows with zero server audio-upload overhead.

## Goals / Non-Goals

- **Goals:**
  - Execute 100% client-side FFT peak detection against a seeded JSON catalog of coin fundamental/harmonic frequencies (with configurable `±1.5%`–`2.5%` tolerance bands).
  - Compute Specific Gravity (`weight_dry_g / weight_submerged_g`) and compare against expected alloy density (`.999 Ag` 10.49, `90% Ag` 10.31, `.9999 Au` 19.32, `22k Au` 17.75, `.9995 Pt` 21.45, `.9995 Pd` 12.02, `.999 Cu` 8.96).
  - Persist structured verification telemetry (`ACOUSTIC_PING`, `CALIPER_SG`, `BLUETOOTH_SCALE`, `SIGMA_PMV`, `XRF`) on `CollectionItem` to surface a `PHYSICALLY VERIFIED` badge.
- **Non-Goals:**
  - Proprietary USB/serial driver reverse-engineering for Sigma Metalytics hardware (users log Sigma/XRF results and optionally attach a photo of the analyzer screen).
  - Guaranteeing 100% counterfeit immunity (UI displays clear guidance that acoustic/SG tests complement, not replace, professional XRF/EM testing).

## Decisions

- **Acoustic Profile Catalog:** Ship a static, versioned TypeScript/JSON catalog (`coinPingProfiles.ts`) containing expected peak frequencies (Hz) and tolerances for 10+ flagship bullion/numismatic coins so it works offline immediately.
- **FFT Peak Matching:** Capture 1.5–2.5 seconds of microphone audio at 44.1/48 kHz (`fftSize = 16384` for ~2.7 Hz bin resolution), apply peak-picking above noise floor in the 1 kHz–16 kHz band, and score matched peaks vs. target profile (`PASS` >= 2/3 primary harmonics within tolerance).
- **Web Bluetooth Scale:** Feature-detect `navigator.bluetooth`; connect to standard GATT Weight Scale (`0x181D`) or common BLE UART scale characteristics (`0xFFE0`), parsing gram readings into the active weight input.
- **Provenance Model:** `PhysicalVerificationLog(item, method, result='PASS'|'FAIL'|'INCONCLUSIVE', measured_weight_g, measured_diameter_mm, measured_thickness_mm, specific_gravity, matched_frequencies_hz, device_model, sensor_wand, evidence_photo, verified_by, verified_at)`.

## Risks / Trade-offs

- **Ambient Coin-Show Noise:** Noisy rooms can introduce false peaks. Mitigated by requiring a pre-ping 300ms ambient noise-floor calibration and showing live SNR/spectrum feedback.
- **Web Bluetooth Support:** Absent on iOS Safari. Mitigated by clean feature detection + manual/Bluetooth-keyboard scale input fallback.
