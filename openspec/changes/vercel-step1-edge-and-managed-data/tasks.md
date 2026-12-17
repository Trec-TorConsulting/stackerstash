# Tasks

## 1. Vercel Edge Configuration & Build-Time Parity

- [ ] 1.1 Add `frontend/scripts/prepare-vercel.mjs` (and wire into Vercel build command) to emit `.well-known/apple-app-site-association`, `.well-known/assetlinks.json`, and `vercel.json` CSP `img-src` from `APPLE_TEAM_ID`, `ANDROID_CERT_SHA256`, and `MEDIA_IMG_ORIGINS`; verify with unit tests covering empty and populated env vars.
- [ ] 1.2 Author `frontend/vercel.json` defining `/specs` -> `/specifications` `301` redirect, `/assets/*` immutable caching, `no-cache`/`no-store` headers on `/sw.js`, `/registerSW.js`, `/manifest.webmanifest`, `/robots.txt`, `/sitemap.xml`, `CORP: cross-origin` on `/og-image.png`, security/CSP/`Permissions-Policy` headers matching `frontend/nginx-security-headers.conf`, `/healthz`/`/readyz`/`/metrics` `404` blocks, and Strangler Fig rewrites to `LEGACY_API_ORIGIN`; verify by validating JSON schema and running automated header assertions against a Vercel preview deployment.
- [ ] 1.3 Update `frontend/src/test-setup.ts` / `marketingSeo.test.tsx` (or add a dedicated Vercel edge parity test) to assert `vercel.json` preserves `HSTS`, `COOP`, `CORP`, `Permissions-Policy: camera=(self), microphone=(self), geolocation=()`, and non-`unsafe-inline` `script-src`; verify `cd frontend && npx vitest run` passes at 100% coverage.

## 2. Cloudflare R2 Object Storage & Presigned Direct Uploads

- [ ] 2.1 Add `django-storages[s3]` and `boto3` to `backend/pyproject.toml` and regenerate `backend/uv.lock`; verify `uv sync` and `backend/.venv/bin/python -c "import storages, boto3"` succeed cleanly.
- [ ] 2.2 Provision a private Cloudflare R2 bucket with strict CORS (`PUT` from `https://stackerstash.com` and preview origins) and lifecycle rule auto-expiring incomplete/unfinalized `staging/*` uploads after `24h`; verify with a test `PutObject` and signed `GetObject` via `boto3`.
- [ ] 2.3 Implement authenticated presigned R2 upload ticket (`POST /api/v1/catalog/items/{item_id}/photos/presign`) and finalize (`POST /api/v1/catalog/items/{item_id}/photos/finalize`) endpoints in `backend/apps/catalog/`, keeping the existing `<= 4 MB` multipart endpoint intact for backwards compatibility; verify pytest tests cover `25 MB` max-size bounds, workspace/ticket ownership checks, disguised HTML/SVG rejection, EXIF/GPS stripping, and cleanup of rejected R2 staging keys at 100% coverage.
- [ ] 2.4 Update `frontend/` upload client to use presigned R2 upload + finalize for photos `> 4 MB` (or unconditionally when R2 presign capability is advertised) while preserving client-side error handling; verify Vitest upload tests pass at 100% coverage.
- [ ] 2.5 Sync existing media files from K3s Longhorn PVC / local media store to Cloudflare R2 (`rclone sync --checksum`), run a `--verify-db` media audit confirming every `ItemPhoto` `image` and `thumbnail` key exists in R2 (zero broken media links), and verify signed `/media/s/...` requests redirect (`302`) and load cleanly across Web and Mobile.

## 3. Managed Neon Postgres & Upstash Redis Migration

- [ ] 3.1 Provision Neon PostgreSQL project (primary branch + `staging` branch) and Upstash Redis TLS database (`rediss://`); record `DATABASE_URL` (pooled), `DIRECT_DATABASE_URL` (unpooled), and `REDIS_URL` in secret manager and Vercel environment variables, and verify `manage.py check --deploy --fail-level WARNING` passes.
- [ ] 3.2 Update `backend/config/settings.py` to support optional `DIRECT_DATABASE_URL` during `migrate`, `DB_DISABLE_SERVER_SIDE_CURSORS` (`DISABLE_SERVER_SIDE_CURSORS=True`), and `CONN_MAX_AGE=0` pooled defaults, and verify `backend/tests/test_config.py` tests pooled/direct DB selection, PgBouncer cursor settings, `sslmode=require`, and local SQLite fallback at 100% coverage.
- [ ] 3.3 Create `scripts/migrate_k3s_to_vercel.sh` (pausing K3s `stackerstash-worker`/`stackerstash-beat`, extracting `FIELD_ENCRYPTION_KEY(S)` from `stackerstash-secrets`, running `pg_dump`/`pg_restore` into Neon `staging` branch, verifying `93`-table row-count parity, and verifying Fernet decryption of every `ProviderCredential` and encrypted dealer seller-ID row) and execute a dry-run migration; verify `bash -n scripts/migrate_k3s_to_vercel.sh`, user login, and `/readyz` health pass.

## 4. Cost-KPI Guardrails & Multi-Client Staging Verification

- [ ] 4.1 Configure billing and usage alerts at `75%` of free/base tier limits across Vercel, Neon, Upstash, and Cloudflare R2, and document exact upgrade thresholds in `docs/OPERATIONS_RUNBOOK.md`.
- [ ] 4.2 Execute full staging smoke checklist on Vercel preview domain backed by `LEGACY_API_ORIGIN` + Neon + Upstash + R2: prerendered SEO HTML (`/`, `/tools/melt`, `/docs`), Verification Lab microphone capture, Google/Apple OAuth CSP, `18 MB` HEIC photo upload, Stripe test checkout, and `mobile/` iOS/Android dev build against preview URL.

## 5. Step 1 Production Cutover & Rollback Readiness

- [ ] 5.1 Expose legacy Django origin at dedicated internal/TLS endpoint (`api-origin.stackerstash.com`) with `/super-admin/` gated to operator VPN/Zero-Trust, run final incremental Postgres + R2 sync during brief maintenance window, and switch `stackerstash.com` / `www.stackerstash.com` DNS to Vercel.
- [ ] 5.2 Verify production `/`, `/api/v1/public/status`, authenticated login, signed R2 media `302` redirects, and native mobile app connectivity, keeping K3s Postgres snapshot and Traefik origin ready for `< 5 min` DNS rollback for 14 days.
