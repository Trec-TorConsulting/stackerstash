# Superseded — migrate-k3s-to-vercel

Status: **Archived / Superseded (0/12 tasks — never implemented; specs NOT synced to `openspec/specs/`)**.
Originally deferred: `2026-12-01`
Archived as superseded: `2026-12-17`

## Why Superseded

This proposal was drafted on `2026-11-19` when the codebase had 16 core models and 3 background tasks, proposing to deploy the full Python Django app (including OpenCV and RapidOCR) directly as a Vercel Python WSGI function with 3 Vercel Crons and `serve_media` streaming. That architecture no longer works for the current 93-model / 322-route / 20-job platform because:

1. `cv2` + `onnxruntime` + `numpy` + `rapidocr-onnxruntime` + Django exceed Vercel's `250 MB` unzipped serverless bundle limit.
2. Item photo uploads (`<= 25 MB`) exceed Vercel's `4.5 MB` serverless request body limit.
3. 20 scheduled jobs + 4 async workflows cannot rely on 3 Vercel Crons or inline-only execution.

## Replaced By

The 5-step Strangler Fig Vercel replatforming roadmap:

1. `openspec/changes/vercel-step1-edge-and-managed-data`
2. `openspec/changes/vercel-step2-ts-platform-and-contract-harness`
3. `openspec/changes/vercel-step3-domain-slices-and-jobs`
4. `openspec/changes/vercel-step4-cv-ocr-microservice-uplift`
5. `openspec/changes/vercel-step5-cutover-and-k3s-retirement`

## Items Salvaged Into Step 1

The still-relevant operational safeguards from this change were folded into `openspec/changes/vercel-step1-edge-and-managed-data`:

- PgBouncer transaction-pooler flags (`DISABLE_SERVER_SIDE_CURSORS=True` via `DB_DISABLE_SERVER_SIDE_CURSORS`, `CONN_MAX_AGE=0`).
- Repeatable `scripts/migrate_k3s_to_vercel.sh` cutover workflow (pausing K3s `stackerstash-worker`/`stackerstash-beat`, extracting `FIELD_ENCRYPTION_KEY(S)` from `stackerstash-secrets`, 93-table row-count parity, and verifying Fernet decryption of every `ProviderCredential` and encrypted dealer seller-ID row).
- Post-sync `--verify-db` audit confirming every `ItemPhoto` `image` and `thumbnail` key resolves in Cloudflare R2.
