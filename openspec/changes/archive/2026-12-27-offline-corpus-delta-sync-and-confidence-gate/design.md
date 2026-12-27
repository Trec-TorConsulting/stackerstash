# Design

## Context

`offlineReferenceCascade.ts` currently exists as unused test-only code with an invalid `category: "BULLION"` return value and ignores 8 of 14 chunks. The manifest route sits behind `WorkspaceAuth` with `no-store`, Mobile has no SQLite DB or on-device OCR, and `vision/services.py` blindly short-circuits on *any* `match_static_reference()` hit regardless of confidence score while sending low-hint images straight to paid BYOK Vision models with no gate telemetry or user override.

## Goals / Non-Goals

**Goals:**
- Deliver sub-10ms offline static corpus lookup on both Web (IndexedDB) and Mobile (`expo-sqlite` + Apple Vision / Google ML Kit) with minimal delta-patch downloads.
- Eliminate wasted Vision AI / BYOK tokens using a deterministic, measurable, transparent confidence gate (`>= 0.88` + required identity completeness).
- Serve immutable, non-PII corpus assets via ETag/CDN-cacheable routes identical between Django today and Vercel/R2 `api-ts/` tomorrow.

**Non-Goals:**
- Caching user/vault data in public CDN endpoints (user data stays strictly isolated and purged on logout/401).
- Shipping a multi-megabyte WASM OCR engine inside the default Web PWA initial bundle (must be opt-in and lazy-loaded).

## Decisions

### 1. Public Immutable Content-Addressed Corpus API
- `GET /api/corpus/manifest.json` — `Cache-Control: public, max-age=300, stale-while-revalidate=3600`, `ETag` + `If-None-Match` -> `304 Not Modified`. Contains `version`, `schema_version`, `sqlite` (`url`, `sha256`, `gzip_bytes`), `chunks` map (each with content-addressed URL & `sha256`), `deltas` index (`from_version -> delta_url`), and optional `tcg_packs`.
- `GET /api/corpus/chunks/{name}.{sha256}.json` — strictly allowlisted against manifest keys (zero path traversal), `Cache-Control: public, max-age=31536000, immutable`.
- `GET /api/corpus/sqlite/{version}.sqlite.gz` — immutable compressed relational SQLite DB for Mobile `expo-sqlite`.
- `GET /api/corpus/deltas/{from}..{to}.json` — `{ upserts: {table: rows[]}, deletes: {table: keys[]}, from_version, to_version, sha256 }`. Clients fall back cleanly to full chunk/SQLite sync when no delta covers their installed version.

### 2. Web PWA Integration & Cache Isolation
- Wire `syncOfflineReferenceBundle()` into app startup (idle callback / background refresh) and `runLocalReferenceCascade()` into `ScanAddPage.tsx` before network upload.
- Fix invalid `category: "BULLION"` -> valid `CollectionItem.Category` (`BAR`, `ROUND`, or `COIN` based on item shape/kind).
- Query all normalized tables (`coin_master_catalog`, `metallurgy_specs`, `varieties_and_errors`, `slab_and_barcode_rules`, `banknotes`, `bullion_refiners`, `storage_fit`, `fractional_cards`, plus installed opt-in TCG packs).
- Wire `BarcodeDetector` (with lazy WASM fallback where unsupported) + updated `certPatterns.ts` in the scan flow.
- Add optional `"Enable offline browser OCR"` toggle in Settings (lazy-loads WASM OCR worker only when enabled).
- **Security invariant:** Keep `stackerstash-offline-corpus` (100% public, non-PII static facts) separate from `stackerstash-offline` user vault snapshots. `purgeClientVaultCaches()` continues to wipe every user/vault/POS/draft cache unconditionally on logout or HTTP 401 without forcing unnecessary re-downloads of the public corpus.

### 3. Native Mobile Offline Engine (`expo-sqlite` + Native OCR)
- Install `expo-sqlite` and build `mobile/src/services/offlineCorpus.ts`:
  - Downloads `.sqlite.gz` on initial sync (verified via SHA-256 before atomic swap).
  - Applies `deltas/{from}..{to}.json` inside a single SQLite transaction on subsequent updates.
  - Exposes sub-10ms indexed lookup methods matching Web's `runLocalReferenceCascade()`.
- Integrate native on-device OCR (**Apple Vision** on iOS, **Google ML Kit Text Recognition** on Android) + native barcode reader in the camera review pipeline so coin-show scans resolve locally with zero cellular signal.

### 4. Deterministic Confidence Gate & Telemetry
Apply the exact same gate contract locally (TS/Mobile) and server-side (`vision/services.py`):
- **Default threshold:** `LOCAL_CONFIDENCE_THRESHOLD = 0.88`.
- **Required identity completeness check:**
  - `COIN`: `series` + `year` + (`denomination` or `mint_mark`)
  - `BAR`/`ROUND`: `metal_type` + `weight_value` + (`mint_or_refiner` or `purity`)
  - `PAPER`: `denomination` + `series_year` + (`country` or `friedberg_number`/`pick_number`)
  - `CARD`: `card_game` + (`set_code` or `set_name`) + `card_number`
  - `SLAB`: `grading_service` + `cert_number` (verified or complete)
- **Gate decisions returned on every identify response:**
  - `LOCAL_PASS`: `local_confidence >= 0.88` AND identity complete AND not flagged `incomplete_slab` -> short-circuit, zero LLM tokens.
  - `ESCALATED_TEXT_LLM`: OCR hints complete enough for text-only LLM; return result only if grounded AND `ai_confidence >= 0.70`.
  - `ESCALATED_VISION`: Local/OCR fell below threshold or fields incomplete; escalate to Vision AI (respecting `allow_ai_escalation: boolean`).
  - `DEFERRED_OFFLINE`: Device offline or `allow_ai_escalation=false` / BYOK confirmation required -> return best local candidate with prompt to escalate later.
- Include `local_confidence: number` and `escalation_reasons: string[]` (e.g., `["LOW_CONFIDENCE", "MISSING_YEAR", "AMBIGUOUS_BARCODE", "USER_FORCED_AI"]`).
- **UI Override & BYOK Guardrail:** Every `LOCAL_PASS` result displays a compact **"Escalate to Vision AI anyway"** button. Workspaces with BYOK keys can toggle `"Ask before paid BYOK Vision escalation"` in Settings.

## Risks / Trade-offs

- **Native OCR dependency size / Expo config:** Verify Apple Vision and Google ML Kit work in Expo prebuild/dev client builds cleanly without breaking existing camera permissions.
- **Bad delta patch leaving corrupt local SQLite:** Apply every delta inside a transaction, verify post-apply version & row checksum, and automatically fall back to clean `.sqlite.gz` download on any error.
- **False `LOCAL_PASS` on rare/worn coins:** Mitigated by requiring BOTH `>= 0.88` AND identity field completeness AND offering the one-tap **"Escalate to Vision AI anyway"** button.
