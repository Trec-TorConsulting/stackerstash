# Proposal

## Why

Counterfeit silver and gold coins (tungsten-core Gold Eagles, clad Morgan Dollars, plated bars) are a pervasive risk at coin shows and peer-to-peer sales. Stackers Stash currently verifies *uploaded photo authenticity* (EXIF/moiré checks), but offers no *physical metallurgy verification*. Collectors must pay separately for single-purpose apps like `Pingcoin` or `Precious Coin Tester` for acoustic resonance checks, manually calculate Archimedes Specific Gravity, hand-type scale weights, and have nowhere to log Sigma Metalytics PMV or XRF readings for resale buyer trust and insurance provenance.

## What Changes

- Add a client-side **Acoustic Ping (FFT) Verifier** using the Web Audio API (and Expo audio capture on mobile) to record a coin's ring, compute Fast Fourier Transform (FFT) resonance peaks in-browser/offline, and match against known alloy frequency profiles (`ASE`, `American Gold Eagle`, `Gold Buffalo`, `Canadian Maple Leaf`, `Krugerrand`, `Morgan/Peace Dollar`, `90% Half/Quarter`, `British Sovereign`, `Gold Panda`).
- Add a **Physical Dimension & Specific Gravity (Archimedes) Calculator** comparing measured `weight_g`, `diameter_mm`, `thickness_mm`, and water-displacement `specific_gravity` against mint tolerances (e.g., `.999 Ag` = `10.49 g/cm³`, `.9999 Au` = `19.32 g/cm³`).
- Add **Web Bluetooth Precision Scale Capture** (supporting standard GATT Weight Scale / BLE serial scale profiles with manual fallback) to auto-fill gram weights during intake or verification.
- Add **Sigma Metalytics & XRF Provenance Logs** (`PhysicalVerificationLog`) recording device model, sensor/wand type, test result (`PASS` / `INCONCLUSIVE` / `FAIL`), timestamp, and optional device-screen photo, granting a `PHYSICALLY VERIFIED` provenance badge on the item.
- Gate tier access: Free (unlimited client-side Acoustic Ping + SG Calculator), Plus+ (unlimited persisted `PhysicalVerificationLog` history + Web Bluetooth scale capture).

## Capabilities

### New Capabilities
- `physical-authenticity-verification`: Client-side FFT acoustic ping verifier, Weight/Diameter/Specific Gravity tolerance calculator, Web Bluetooth scale capture, and Sigma Metalytics / XRF verification provenance logging.

## Impact

- **Backend**: `PhysicalVerificationLog` model + migration; `/api/v1/catalog/items/{item_id}/verifications` endpoints; reference acoustic frequency & specific-gravity profile catalog endpoint/JSON.
- **Frontend (PWA)**: **Verification Lab** drawer/page + Item Detail tab with real-time Web Audio `AnalyserNode` FFT spectrum visualizer, SG calculator, Web Bluetooth scale connector, and Sigma/XRF log form.
- **Offline PWA**: Acoustic frequency profiles and SG calculator work 100% offline via IndexedDB/bundle.
