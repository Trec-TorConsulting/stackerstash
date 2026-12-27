# Design

## Context

Physical authenticity checks currently suffer from four structural flaws:
1. Three incompatible acoustic ping tables (`authentication.py` uses synthetic 2× harmonics like Morgan `6220/12440/17200 Hz`, `coinPingProfiles.ts` uses `3650 Hz`, and `counterfeit_diagnostics.json` uses `5980/8520/11450 Hz`), while `coinPingProfiles.ts` also lists Chinese Pandas at `31.103g` instead of `30.00g` (post-2016 metric change).
2. `coinPingProfiles.ts` applies `dryG / (dryG - wetG)` (under-balance suspended weight) without explaining the test rig, which gives bogus SG values when a collector places a tared cup of water on a pocket scale and reads displaced water mass directly (`dryG / displacedG`).
3. `POST /items/{id}/verifications` accepts client-provided `passed` without validating measured values against catalog tolerances, runs behind a `PLUS` tier gate with a 50/mo cap, and causes an N+1 `.exists()` query during `list_items`.
4. Mobile only records a single unvalidated weight input and omits tolerances, SG, dimensions, magnet test, acoustic ping, and counterfeit callouts.

## Goals / Non-Goals

**Goals:**
- Provide fast, indexed per-item authentication summary columns on `CollectionItem` enabling SQL filtering/sorting (`physical_auth_status`, `last_verified_at`, `magnetic_response`) and zero N+1 queries.
- Standardize one physically verified multi-mode resonance table `(f1, f2, f3)` and alloy SG table across backend, Web, and Mobile.
- Evaluate tolerances deterministically server-side and locally offline.
- Ensure counterfeit safety tools (calculators, tolerances, key-date diagnostics) are free and offline for all tiers.

**Non-Goals:**
- Replacing certified XRF/Sigma laboratory hardware or guaranteeing authenticity legally (UI carries clear advisory disclaimer).
- Modifying image authenticity/glare checks (covered by `image-authenticity-and-quality-gate`).

## Decisions

### 1. Denormalized Indexed Summary on `CollectionItem` + Extended `PhysicalVerificationLog`
Add columns to `CollectionItem`:
- `physical_auth_status` (`CharField(16)`: `UNVERIFIED`, `PASSED`, `WARNING`, `FAILED`, default `UNVERIFIED`)
- `last_verified_at` (`DateTimeField`, null=True)
- `measured_weight_g` (`DecimalField(12, 4)`, null=True)
- `measured_diameter_mm` (`DecimalField(10, 3)`, null=True)
- `measured_thickness_mm` (`DecimalField(10, 3)`, null=True)
- `measured_sg` (`DecimalField(8, 4)`, null=True)
- `measured_ping_hz` (`DecimalField(10, 2)`, null=True)
- `magnetic_response` (`CharField(24)`: `UNKNOWN`, `NON_MAGNETIC`, `DIAMAGNETIC_SLIDE`, `WEAKLY_MAGNETIC`, `STRONGLY_MAGNETIC`, default `UNKNOWN`)
- `weight_tolerance_g` (`DecimalField(8, 4)`, null=True)
- `specific_gravity_target` (`DecimalField(8, 4)`, null=True)
- `ping_frequency_hz_target` (`DecimalField(10, 2)`, null=True)

Composite B-tree indexes on `CollectionItem`:
- `(workspace, physical_auth_status)`
- `(workspace, last_verified_at)`
- `(workspace, magnetic_response)`

Extend `PhysicalVerificationLog`:
- `dry_weight_g` (`DecimalField(12, 4)`, null=True), `wet_weight_g` (`DecimalField(12, 4)`, null=True)
- `sg_method` (`CharField(20)`: `TARED_WATER_CUP`, `SUSPENDED_WEIGHT`, default `TARED_WATER_CUP`)
- `magnetic_response` (`CharField(24)`, default `UNKNOWN`)
- `f1_hz`, `f2_hz`, `f3_hz` (`DecimalField(10, 2)`, null=True)
- `reed_count_measured` (`PositiveSmallIntegerField`, null=True)
- `evaluated_tolerance_details` (`JSONField`, default `dict`)
- `Meta.indexes`: `(item, passed)`, `(workspace, -created_at)`.

When a `PhysicalVerificationLog` is saved (inside `transaction.atomic()`), update the parent `CollectionItem`'s denormalized summary columns atomically. Update `list_items` serializer to read `item.physical_auth_status` directly instead of calling `_item_physically_verified()`.

### 2. Dual-Method Specific Gravity Formula
- `TARED_WATER_CUP` (default, standard pocket scale + cup of water tared to `0.00g`): `SG = dry_weight_g / water_displaced_g` (where `wet_weight_g` is the positive reading when the coin is fully suspended by thread inside the tared water cup without touching bottom/sides).
- `SUSPENDED_WEIGHT` (analytical under-balance / bridge rig): `SG = dry_weight_g / (dry_weight_g - submerged_weight_g)`.
- Guard against division by zero, negative/impossible readings (`water_displaced_g <= 0` or `submerged_g >= dry_g`), and apply water-density temperature default `1.000 g/cm³` (room temp ~20°C).

### 3. Unified Physical Constants & Multi-Mode Flexural Resonance Table
- Replace the 3 conflicting ping tables with a single canonical static data artifact compiled to both backend and client bundles:
  - Genuine circular-plate flexural/saddle vibration modes `(f1, f2, f3)` in Hz (e.g., non-harmonic modal ratios consistent with real silver/gold coins; never synthetic `2 * f1`), with `tolerance_pct`, `alloy`, `expected_weight_g`, `weight_tolerance_g`, `diameter_mm`, `thickness_mm`, `edge_type`, `reed_count`, `magnetic_response`, and `sg_target`.
  - Distinguish **pre-2016 Chinese Silver Panda (`31.103g`)** from **2016+ Chinese Silver Panda (`30.00g`)**.
  - Unify 90% silver US coin SG target to **`10.31 ± 0.12`**.
  - Repair the 2 column-shifted rows in Part 7 (`DIAG_BUL_BRITANNIA_AU`, `DIAG_BUL_GEIGER_BAR`).

### 4. Server-Side Deterministic Tolerance Evaluator
Create `backend/apps/verification/evaluator.py` returning `{ overall_status: PASSED | WARNING | FAILED, checks: [{ field, measured, expected, tolerance, status, message }] }`:
- Weight: `PASSED` within mint/wear tolerance; `WARNING` within `1.5×` tolerance (for heavily worn circulated coins); `FAILED` beyond `1.5×` tolerance.
- Diameter/thickness: `PASSED`/`FAILED` against catalog tolerances (default `±0.15 mm` / `±0.12 mm` when unspecified).
- SG: `PASSED` within `sg_tolerance` (default `±0.15`), `FAILED` outside; emit counterfeit material hint when SG matches tungsten (`19.25` vs `17.45` 22K) or lead/copper-nickel (`8.8–11.3`).
- Magnetic response: `STRONGLY_MAGNETIC` immediately returns `FAILED` for non-magnetic precious metals and `1943` copper/bronze cents, and `PASSED` for `1943` steel cents / `1944` wrong-planchet steel cents.
- Acoustic ping: compare detected `f1`/`f2`/`f3` peaks against modal frequencies within `tolerance_pct`.

### 5. Tier Policy (Safety Is Not Paywalled)
- Offline/local calculators, catalog tolerances, acoustic ping testing, and counterfeit diagnostic cards are **free for all tiers**.
- Remove the hard `PLUS` gate blocking basic per-item verification status recording (allow generous monthly quota on `FREE`, unlimited on paid tiers, or free summary updates) so counterfeit guardrails protect every collector.

### 6. Mobile Two-Phase Delivery
- **Phase 1:** Dynamic item-spec Verification Lab on Mobile (weight/caliper/thickness/reed/magnet inputs, dual-mode SG calculator, Web/Expo-AV reference target tone playback so users can compare by ear, server-verified log persistence, inline key-date counterfeit diagnostic cards).
- **Phase 2:** Native PCM audio capture + FFT peak extraction (`react-native-audio-api` or native Expo module) matching the unified `(f1, f2, f3)` table.

## Risks / Trade-offs

- **Ambient noise & capsule damping during acoustic ping:** Coins must be balanced on a fingertip or ping clip out of capsules. UI provides clear placement guide and falls back gracefully to `WARNING` / inconclusive rather than false `FAILED`.
- **Historical worn coins vs. strict mint weight:** Circulated pre-1965 silver can lose 1–3% weight; evaluator separates `WARNING` (plausible wear) from `FAILED` (out-of-spec counterfeit range).
- **Audio reference frequency audibility:** High overtones (`>15 kHz`) are inaudible on phone speakers; reference playback synthesizes `f1` and lower audible modes accurately.
