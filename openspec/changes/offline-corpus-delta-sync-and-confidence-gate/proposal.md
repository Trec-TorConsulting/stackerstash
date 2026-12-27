# Proposal

## Why

The local-first offline vision and corpus architecture is currently broken or unwired across every tier:
- **Public corpus delivery is non-CDN-cacheable and incomplete:** Offline manifest/chunks currently sit behind authenticated `WorkspaceAuth` with `Cache-Control: no-store` at `/api/v1/catalog/reference/offline-manifest`, have **no `.sqlite.gz` download endpoint**, and have **no delta-patch endpoint** (forcing full chunk re-downloads).
- **Web PWA offline cascade is dead code:** `frontend/src/lib/offlineReferenceCascade.ts` is imported ONLY by tests (never called by `ScanAddPage.tsx`), returns an invalid `category: "BULLION"` enum rejected by API validation, ignores 8 of 14 chunks, leaves `certPatterns.ts` unwired, and has zero lifecycle integration with Service Worker precaching or `purgeClientVaultCaches()`.
- **Native Mobile has zero offline corpus engine:** `mobile/` lacks `expo-sqlite`, local corpus sync, `.sqlite.gz` delta updates, and on-device OCR (**Apple Vision** / **Google ML Kit**), sending every image straight to the server.
- **Deterministic confidence gate bugs in `vision/services.py`:** `LOCAL_CATALOG` short-circuits immediately **with zero numeric confidence threshold** (a weak partial keyword match blocks Vision AI), `OCR_TEXT` triggers on raw character count (`>= 25`) without gating output confidence, there is no structured `gate_decision` / `local_confidence` / `escalation_reasons` telemetry, and paid BYOK escalation fires automatically with no per-request opt-out or confirmation guardrail.

## What Changes

- **Public, CDN-cacheable, ETag/304 corpus & delta-sync endpoints (Django + Vercel/R2 portable):**
  - `GET /api/corpus/manifest.json`
  - `GET /api/corpus/chunks/{name}.{sha256}.json` (immutable, `Cache-Control: public, max-age=31536000, immutable`)
  - `GET /api/corpus/sqlite/{version}.sqlite.gz` (immutable compressed SQLite bundle for Mobile `expo-sqlite`)
  - `GET /api/corpus/deltas/{from}..{to}.json` (small incremental upsert/delete patches between versions)
  - Keep existing authenticated `/api/v1/catalog/reference/offline-manifest` as a temporary alias during rollout.
- **Web PWA live offline cascade (`frontend/`):** Wire `offlineReferenceCascade.ts` into `ScanAddPage.tsx` and app lifecycle; fix invalid `category: "BULLION"` -> `BAR`/`ROUND`/`COIN`; query all normalized tables (including optional installed TCG packs); integrate `BarcodeDetector` (+ WASM fallback) in scan flow; add optional lazy-loaded WASM OCR toggle (keeping default PWA bundle lean); keep the non-PII public corpus separate from `purgeClientVaultCaches()` while continuing to strictly purge all user/vault caches on logout/401.
- **Native Mobile offline engine (`mobile/`):** Install `expo-sqlite` synced from `/api/corpus/sqlite/{version}.sqlite.gz` + delta patches for sub-10ms offline coin-show lookups; integrate native on-device OCR (**Apple Vision** on iOS / **Google ML Kit** on Android) + native barcode scanning before escalating online.
- **Deterministic Confidence Gate (local + server `vision/services.py`):** Short-circuit before Vision AI / BYOK **only when** `confidence >= 0.88` **AND** required identity fields are resolved (`series` + `year` + `denomination`/`mint` for coins, or equivalent asset-class identity keys). Replace raw `len(ocr_text) >= 25` `OCR_TEXT` trigger with field-completeness gating. Emit structured `{ gate_decision, local_confidence, escalation_reasons[] }` telemetry (`LOCAL_PASS` | `ESCALATED_TEXT_LLM` | `ESCALATED_VISION` | `DEFERRED_OFFLINE`), add one-tap **"Escalate to Vision AI anyway"** UI override, and support optional BYOK pre-escalation confirmation guardrail (`allow_ai_escalation` flag).

## Capabilities

### Modified Capabilities
- `pwa-progressive-and-offline-appraisal`: Wire `offlineReferenceCascade.ts` into `ScanAddPage.tsx`, fix invalid `"BULLION"` category, integrate `BarcodeDetector` + optional lazy-loaded WASM OCR, and separate non-PII public corpus from `purgeClientVaultCaches()`.
- `native-mobile-client`: Add `expo-sqlite` synced corpus database with delta updates and native on-device OCR (Apple Vision / Google ML Kit) + barcode scanning for offline coin-show identification.
- `vision-identification`: Enforce deterministic confidence gate (`>= 0.88` + required identity fields), return structured `gate_decision`/`local_confidence`/`escalation_reasons` telemetry, add manual Vision AI escalation override, and add BYOK pre-escalation confirmation guardrail.
- `server-reference-cache`: Serve public non-PII, ETag/304 CDN-cacheable `/api/corpus/manifest.json`, immutable content-addressed chunks, `.sqlite.gz`, and delta patches portable to Vercel/R2 `api-ts/`.

## Impact

- **Backend:** `backend/config/urls.py`, `backend/apps/catalog/reference_api.py`, `backend/apps/vision/services.py`, corpus delta generator.
- **Web PWA (`frontend/`):** `offlineReferenceCascade.ts`, `ScanAddPage.tsx`, `offlineCache.ts`, `certPatterns.ts`, `SettingsPage.tsx` (optional WASM OCR toggle).
- **Native Mobile (`mobile/`):** `package.json` (`expo-sqlite`, ML Kit / Vision OCR wrapper), new `services/offlineCorpus.ts`, `ScanReviewScreen.tsx`, `GuidedCameraScreen`.
- **Edge / Portability:** Static content-addressed routes map 1:1 to Cloudflare R2 / Vercel Blob CDN hosting for `vercel-step1..5`.
