# API-First Cross-Platform Client Contract

All Stacker Stash clients — **Web PWA**, **iOS Native**, and upcoming **Android Native** — must act as thin clients over the same backend-authoritative API contract. Platform-specific code is strictly limited to OS hardware adapters (camera streams, torch, haptics, sensors, NFC, secure storage).

## 1. Guided Capture Golden Standard (iOS, Android, Web PWA)
- Open in **Auto-Detect** mode with **Auto-Snap ON** by default; render tracking corner brackets instead of forcing a locked circular coin reticle.
- Capture the **full unclipped sensor frame** (typically `4:3`); never pre-crop to `1:1`, `3:4`, or `16:9` inside the client.
- Use the shared `guidedLock` state machine:
  - Center radius `<= 0.28`, `cx/cy` within `0.24..0.76`, edge cutoff `0.03`, centered inset `0.34..0.66`.
  - Inset `coreEdge` blur check so textured desk mats never mask a blurry coin.
  - `handInFrame` finger rejection and localized glare hotspot gate (`hotspotFraction >= 0.08`).
  - **4.0s** reverse flip arm window, front-to-back shape lock, zoom reset to `1x` on Back, and full lock completion before auto-snapping Back.
- Live slab QR/barcode detection (`qr`, `code-128`, `code-39`, `data-matrix`, `pdf-417`, `ean-13`, `upc-e`), resolved via `POST /api/v1/vision/parse-code`.
- Progressive-enhancement overhead level bubble (accelerometer on iOS/Android; `DeviceOrientationEvent` on mobile browsers; omitted on desktop).
- Offer a one-tap **Save & Scan Next** loop that resets state and returns directly to Step 1 (Front).

## 2. Single Backend Image Processing Pipeline
- **No destructive client-side auto-crop** (`autoCrop.ts` staging crop and `harmonizeCropPair` are retired).
- Upload upright, EXIF-stripped full-frame images (`<= 2048px`) with:
  - `auto_crop=true`
  - `clean_cutout=true`
  - `remove_background=true`
  - `shape_hint` (`coin`, `slab`, `bar`, `note`, or `rect` — prefer `/api/v1/vision/identify` `recommended_shape_hint`)
- Only send `auto_crop=false` + `clean_cutout=false` when the user explicitly confirms a manual crop/rotate adjustment.
- For manual re-crops of existing vault photos, pass `replace_photo_id=<photo.id>` so the backend updates the record in-place, preserves `is_primary`, regenerates variants, and deletes superseded files without creating duplicates.

## 3. Canonical 3-Step Intake Lifecycle (Single, Batch & Offline Replay)
1. `POST /api/v1/catalog/items` with `auto_appraise: false` whenever photos are attached (`auto_appraise: true` only for photo-less manual/CSV creates).
2. Sequential `POST /api/v1/catalog/items/{item_id}/photos` (`OBVERSE` first, then `REVERSE`) with `Idempotency-Key` headers.
3. `POST /api/v1/valuation/items/{item_id}/appraise` after photos finish uploading.

## 4. Authoritative API-First Domain Endpoints
| Process | Endpoint | Purpose |
|---|---|---|
| Vision identification & validation | `POST /api/v1/vision/identify` | Returns candidate plus additive `recommended_shape_hint`, `required_fields`, `validation_warnings`, and `duplicate_match`. |
| Duplicate detection | `POST /api/v1/catalog/items/check-duplicate` | Normalized check across `cert_number`, `serial_number`, and `assay_serial` (with `CARD` title scoping and optional `exclude_item_id`). |
| Slab barcode / QR parsing | `POST /api/v1/vision/parse-code` | Canonical parser across all 13 grading services & formats. |
| Verification profiles | `GET /api/v1/catalog/reference/verification-profiles` | Canonical acoustic ping profiles and physical tolerance tables (also emitted to offline corpus chunk `verification_profiles`). |
| Physical verdict evaluation | `POST /api/v1/catalog/items/{item_id}/verifications` | Authoritative pass/warning/fail verdict computed exclusively server-side. |

## 5. Offline Outbox Parity
- Android Native, iOS Native (`offlineQueue.ts`), and Web PWA (`offlineCache.ts` + `scanOutboxReplay.ts`) must queue failed-offline scan submissions with persisted photo binaries and `Idempotency-Key` values, then replay the 3-step sequence automatically on reconnect without creating duplicates.
