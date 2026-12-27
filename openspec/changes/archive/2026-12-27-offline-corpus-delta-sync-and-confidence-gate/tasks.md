# Tasks

## 1. Public Immutable Corpus & Delta-Sync Endpoints

- [x] 1.1 Add delta-patch generator to `scripts/compile_static_corpus.py` emitting `deltas/{from}..{to}.json` alongside content-addressed chunks and `{version}.sqlite.gz`.
- [x] 1.2 Add public non-PII routes (`GET /api/corpus/manifest.json` with `ETag`/304, `/api/corpus/chunks/{name}.{sha256}.json`, `/api/corpus/sqlite/{version}.sqlite.gz`, `/api/corpus/deltas/{from}..{to}.json`) with strict manifest allowlisting and immutable cache headers; keep legacy `/api/v1/catalog/reference/offline-manifest` alias temporarily.

## 2. Deterministic Confidence Gate (`backend/apps/vision/`)

- [x] 2.1 Implement shared confidence gate evaluator (`LOCAL_CONFIDENCE_THRESHOLD = 0.88` + category identity-completeness rules) in `vision/services.py` replacing blind `LOCAL_CATALOG` short-circuit and raw `len(ocr_text) >= 25` trigger.
- [x] 2.2 Gate `OCR_TEXT` responses on `ai_confidence >= 0.70`, emit `{ gate_decision, local_confidence, escalation_reasons[] }`, and support `allow_ai_escalation` / `force_vision_ai` params.

## 3. Web PWA (`frontend/`)

- [x] 3.1 Wire `syncOfflineReferenceBundle()` into app lifecycle (with delta-patch support) and `runLocalReferenceCascade()` into `ScanAddPage.tsx`; fix invalid `category: "BULLION"` -> `BAR`/`ROUND`/`COIN` and query all normalized tables + installed opt-in TCG packs.
- [x] 3.2 Wire `BarcodeDetector` (+ lazy WASM fallback) and updated `certPatterns.ts` into scan flow; add optional lazy-loaded WASM OCR toggle in `SettingsPage.tsx`.
- [x] 3.3 Add `"Escalate to Vision AI anyway"` button and `"Ask before paid BYOK Vision escalation"` setting; verify `purgeClientVaultCaches()` wipes all user caches while preserving non-PII `stackerstash-offline-corpus`.

## 4. Native Mobile (`mobile/`)

- [x] 4.1 Add `expo-sqlite` dependency and implement `mobile/src/services/offlineCorpus.ts` (SHA-256-verified `.sqlite.gz` bootstrap, transactional delta-patch updates, fallback rebuild on error).
- [x] 4.2 Integrate native on-device OCR (**Apple Vision** on iOS / **Google ML Kit** on Android) + native barcode reader in the scan pipeline executing local SQLite lookup before server upload.
- [x] 4.3 Add `"Escalate to Vision AI anyway"` override and BYOK confirmation guardrail to Mobile scan review & `SettingsScreen.tsx`.

## 5. Verification

- [x] 5.1 Add backend tests for ETag/304, traversal rejection, delta patch application, confidence gate (`< 0.88` escalates, `>= 0.88` + complete passes), `OCR_TEXT >= 0.70` gate, `force_vision_ai`, and `allow_ai_escalation=false`.
- [x] 5.2 Add frontend Vitest and mobile Jest tests for no-`"BULLION"` category, logout cache isolation, delta-patch rollback, and offline `expo-sqlite` lookup speed/correctness.
- [x] 5.3 Document R2/Vercel Blob static CDN mapping for `vercel-step1..5` parity.
