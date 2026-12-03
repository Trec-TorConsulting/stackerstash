# Tasks

## 1. Verification provenance backend

- [x] 1.1 Add `PhysicalVerificationLog` model and migration linked to `CollectionItem` and optional evidence photo
- [x] 1.2 Implement `GET/POST /api/v1/catalog/items/{item_id}/verifications` endpoints with `PLUS`+ quota enforcement for persisted logs and `PHYSICALLY VERIFIED` badge flag on `ItemOut`

## 2. Client-side Acoustic Ping FFT & SG Calculator

- [x] 2.1 Author offline `coinPingProfiles.ts` catalog (ASE, AGE, Buffalo, Maple, Krugerrand, Morgan/Peace, 90% Half/Quarter, Sovereign, Panda) and alloy SG density table
- [x] 2.2 Implement Web Audio `AudioContext` + `AnalyserNode` (`fftSize=16384`) ambient calibration, peak-picking, and resonance matcher; verify unit tests on synthetic sine-sum buffers
- [x] 2.3 Implement Weight/Diameter/Thickness/Specific Gravity tolerance calculator; verify unit tests for `.999 Ag`, `.9999 Au`, and out-of-tolerance detection

## 3. Web Bluetooth Scale & Sigma/XRF Lab UI

- [x] 3.1 Implement `navigator.bluetooth` BLE scale reader hook with graceful fallback when unsupported
- [x] 3.2 Build **Verification Lab** page/drawer and `ItemDetailPage` Verification tab (live FFT spectrum, SG calc, BLE scale button, Sigma/XRF log form, `PHYSICALLY VERIFIED` badge)
- [x] 3.3 Run backend pytest and frontend vitest/build checks
