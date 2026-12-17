# Design

## Context

See `proposal.md` for motivation. Today `frontend/` is built as a Vite + React 19 SPA with static HTML prerendering (`scripts/prerender.mjs`) and served by Nginx (`frontend/nginx.conf`), which also proxies `/api/`, `/super-admin/`, `/static/`, and `/media/` to Django on K3s, substitutes `MEDIA_IMG_ORIGINS` (`30-media-csp.sh`) and `.well-known` mobile universal-link files (`40-well-known.sh`) at container startup, and allows `client_max_body_size 25m`. Meanwhile, `backend/config/settings.py` already has `MEDIA_STORAGE_BACKEND=s3` logic for Cloudflare R2, but `backend/pyproject.toml` does not yet list `django-storages[s3]` or `boto3`, and uploads currently stream multipart bytes directly through `/api/v1/catalog/items/{id}/photos`.

Vercel enforces a **4.5 MB** request body limit on serverless/proxy invocations and does not run Nginx entrypoint shell scripts at runtime. Step 1 puts Vercel in front of `stackerstash.com` and moves stateful Postgres, Redis, and Media onto Neon, Upstash, and Cloudflare R2 with **$0/mo** baseline cost and zero disruption to local Docker Compose/SQLite or `mobile/`.

## Goals / Non-Goals

**Goals:**
- Serve `frontend/` (SPA + prerendered SEO HTML + PWA assets) from Vercel Edge with 100% security-header, CSP, and `.well-known` parity.
- Proxy unmigrated `/api/*`, `/media/*`, `/static/*`, and gated `/super-admin/*` routes cleanly to `LEGACY_API_ORIGIN` during the multi-month Strangler Fig transition.
- Move production media to Cloudflare R2 (`$0` egress) and ship direct-to-R2 presigned uploads so `<=25 MB` multi-photo uploads work behind Vercel without touching the `4.5 MB` limit.
- Migrate production PostgreSQL to Neon and Redis to Upstash on `$0` free tiers with explicit `75%` quota alerts and non-breaking upgrade paths.
- Keep `docker-compose.yml`, local SQLite dev, and `mobile/` completely operational throughout Step 1.

**Non-Goals:**
- Writing the new TypeScript API (`api-ts/`) or Drizzle schema (covered in Step 2).
- Migrating Celery Beat jobs to Inngest (covered in Step 3).
- Extracting `image_processing.py` / `ocr.py` to Cloud Run (covered in Step 4).
- Decommissioning K3s or removing legacy Django code (covered in Step 5).

## Decisions

1. **Vercel `frontend/` Root + Build-Time Manifest/CSP Generation (vs. Runtime Edge Middleware)**
   - **Choice**: Generate `.well-known/apple-app-site-association`, `.well-known/assetlinks.json`, and `vercel.json` CSP headers (injecting `MEDIA_IMG_ORIGINS`) via a deterministic Node build script (`frontend/scripts/prepare-vercel.mjs`) invoked during Vercel build.
   - **Rationale**: Zero runtime Edge Function invocation cost (`$0` compute), static CDN caching, and exact parity with `30-media-csp.sh` / `40-well-known.sh`. Docker builds continue using the existing entrypoint scripts untouched.
   - **Alternative rejected**: Vercel Edge Middleware rewriting CSP headers on every HTML request (adds edge middleware invocations and complexity for static config).

2. **Direct-to-R2 Presigned Uploads + Finalize Endpoint (vs. Proxy Buffering / Splitting)**
   - **Choice**: Two-step upload flow (`POST /api/v1/catalog/items/{id}/photos/presign` → client `PUT` directly to private R2 staging key `staging/<ws_id>/<uuid>` with strict `Content-Length` & `Content-Type` signed conditions → `POST /api/v1/catalog/items/{id}/photos/finalize`). Keep existing multipart endpoint for files `<= 4 MB` and local dev backwards compatibility so existing mobile builds continue working until updated.
   - **Rationale**: Bypasses Vercel's `4.5 MB` payload ceiling cleanly, supports full `25 MB` high-res/HEIC uploads, and keeps server-side `safe_open_image()`, EXIF/GPS stripping, and OpenCV processing 100% intact on finalize.
   - **Alternative rejected**: Client-side downscaling before upload (would violate the non-negotiable image-quality uplift mandate).

3. **Neon Pooled vs. Direct URLs + Upstash TLS (`rediss://`)**
   - **Choice**: Support `DATABASE_URL` (Neon `-pooler` host, `sslmode=require`, `CONN_MAX_AGE=0` serverless default when pooled/Vercel unless `DB_CONN_MAX_AGE` is overridden, and `DISABLE_SERVER_SIDE_CURSORS=True` via `DB_DISABLE_SERVER_SIDE_CURSORS=true` for PgBouncer transaction mode) and `DIRECT_DATABASE_URL` (non-pooler host for `manage.py migrate` / Drizzle Kit), plus Upstash Redis via `rediss://:password@host:port`.
   - **Rationale**: Prevents PgBouncer transaction-pooling DDL lock and named-cursor failures during Steps 1–3 and prepares Neon for Step 2/3 serverless drivers.

4. **Cost-KPI Free-Tier & Upgrade Matrix (Step 1 Baseline)**
   | Service | Step 1 Free / Lean Tier | Free Quota Ceiling | 75% Alert Trigger | Next Paid Tier & Trigger |
   | :--- | :--- | :--- | :--- | :--- |
   | **Vercel** | Hobby (`$0`, preview/staging) → Pro (`$20/mo`, commercial prod) | 100 GB (Hobby) / 1 TB (Pro) Fast Data Transfer | 75% transfer or edge reqs | Pro (`$20/mo`) required for commercial TOS + team + longer timeouts |
   | **Neon Postgres** | Free (`$0/mo`) | 0.5–1 GB storage, 100 CU-hrs/mo | 75 CU-hrs or 75% storage | Launch (`$19/mo` or usage `$0.106/CU-hr`) when active hrs/branching exceed free |
   | **Upstash Redis** | Free (`$0/mo`) | 500k commands/mo, 256 MB | 375k commands/mo | Fixed `$10/mo` plan when Celery/Django cache commands exceed free |
   | **Cloudflare R2** | Free (`$0/mo`) | 10 GB storage, 1M Class A, 10M Class B, `$0` egress | 7.5 GB or 750k Class A | Pay-as-you-go (`$0.015/GB-mo`, still `$0` egress) |

   > **Important Step 1 Caveat**: While legacy Django Celery Beat continues running `1-minute` and `5-minute` jobs against Neon/Upstash during Steps 1–2, Neon will stay awake (`~720 hrs/mo` of `0.25–0.5 CU`) and Upstash commands will be higher. Step 1 documents keeping Beat pointed at Neon Launch (`~$15–$25/mo`) OR optionally pausing non-critical K3s Beat polling until Step 3 Inngest idle-aware jobs take over, hitting `$0` free-tier targets cleanly after Step 3.

## Risks / Trade-offs

- **Risk**: Vercel proxy timeout (`10s` Hobby / up to `300s` Pro) on slow legacy Vision AI calls (`POST /api/v1/vision/identify`) or large CSV imports → **Mitigation**: Run Step 1 production on Vercel Pro (`maxDuration` tuned) or route heavy async jobs through existing Celery async queue (`202` polling), and configure `LEGACY_API_ORIGIN` via dedicated `api-origin.stackerstash.com` DNS record (not circular `stackerstash.com`).
- **Risk**: CORS mismatch when browser uploads directly to Cloudflare R2 presigned URL → **Mitigation**: Apply strict R2 bucket CORS policy allowing `PUT` only from `https://stackerstash.com` and configured preview origins, exposing only `ETag`.
- **Risk**: CSP `img-src` blocks R2 redirect URLs (`302` from `/media/s/...`) → **Mitigation**: Set `MEDIA_IMG_ORIGINS` to the exact R2 endpoint/custom domain (`https://media.stackerstash.com` or R2 S3 endpoint) at build time and verify with an automated CSP header test.
- **Risk**: `/super-admin/` exposed to public internet through Vercel rewrite → **Mitigation**: Protect `/super-admin/*` with Cloudflare/Vercel Access / IP allowlist or disable public `/super-admin/` rewrite (`404`) when Django Admin is only accessed via internal VPN/K3s port-forward.

## Migration Plan

1. Provision Cloudflare R2 bucket, Neon project, Upstash Redis database, and Vercel project with `75%` usage/billing alerts enabled on each provider.
2. Add `django-storages[s3]` + `boto3` and presigned upload endpoints to `backend/`; deploy to K3s staging and run `rclone sync` to backfill `/media` into R2 with parity checksums and `--verify-db` `ItemPhoto` key-existence verification.
3. Scale down K3s background writers (`stackerstash-worker`, `stackerstash-beat`), extract `FIELD_ENCRYPTION_KEY(S)` from `stackerstash-secrets`, and run a repeatable `scripts/migrate_k3s_to_vercel.sh` cutover runner (`pg_dump --format=custom --no-owner` → `pg_restore` to Neon) verifying `93`-table row-count parity, Fernet decryption of every `ProviderCredential` and encrypted dealer seller-ID row, and signed R2 media URLs against staging Django pointing at Neon + Upstash + R2.
4. Deploy `frontend/` to a Vercel preview domain pointing `LEGACY_API_ORIGIN` at staging Django; validate Web PWA, `Permissions-Policy` (Verification Lab mic), Google/Apple OAuth CSP, presigned `18 MB` photo upload, and `mobile/` E2E against the Vercel preview origin.
5. **Production Cutover**: Pause K3s `stackerstash-worker`/`stackerstash-beat` during a brief (~5 min) read-only maintenance window for final `scripts/migrate_k3s_to_vercel.sh` incremental sync + `93`-table/Fernet/`--verify-db` checks, switch `stackerstash.com` and `www.stackerstash.com` DNS to Vercel, verify `https://stackerstash.com` health & mobile app, and keep K3s Traefik/Postgres read-only snapshot for 14 days as instant DNS rollback.
