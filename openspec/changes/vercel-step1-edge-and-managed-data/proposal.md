# Proposal

## Why

Moving Stacker Stash to a 100% Vercel-native stack in one big-bang rewrite would freeze product releases for months and risk regressions across 322 API routes, mobile apps, and 93 database tables. Step 1 establishes the Vercel Edge, managed data, and object storage foundation on day one—hosting `frontend/` on Vercel while proxying API/admin traffic to the existing Django backend and migrating Postgres, Redis, and media off self-hosted K3s storage onto Neon, Upstash, and Cloudflare R2 at $0/mo baseline cost (upgrading smoothly as usage grows).

## What Changes

- Host the existing React 19 + Vite PWA (`frontend/`) directly on Vercel with full edge parity for security headers, CSP (`MEDIA_IMG_ORIGINS` + OAuth origins), `Permissions-Policy`, cache headers, static HTML prerendering, `/specs` → `/specifications` 301 redirect, and build-time `.well-known` mobile universal/app-link manifest generation (`APPLE_TEAM_ID`, `ANDROID_CERT_SHA256`).
- Configure Vercel Edge rewrites (`vercel.json`) as a Strangler Fig proxy forwarding `/api/*`, `/media/*`, `/static/*`, and access-gated `/super-admin/*` to the legacy Django origin (`LEGACY_API_ORIGIN`), while blocking `/healthz`, `/readyz`, and `/metrics` from public internet edge exposure.
- Package `django-storages[s3]` and `boto3` explicitly in `backend/pyproject.toml`, provision a private Cloudflare R2 bucket (`$0` egress, 10 GB free tier), migrate existing local/Longhorn media to R2, and introduce presigned direct-to-R2 photo upload tickets + finalize endpoints so uploads up to 25 MB bypass Vercel's 4.5 MB request body limit without losing any raster quality.
- Provision Neon PostgreSQL (`sslmode=require`) and Upstash Redis (`rediss://`) starting on `$0` free tiers, migrate production state from K3s Postgres to Neon, configure billing/quota alerts at 75% of free limits, and preserve local SQLite / Docker Compose development workflows untouched.

## Capabilities

### New Capabilities

- `vercel-edge-platform`: Vercel Edge hosting, `vercel.json` routing/caching/security headers, build-time `.well-known` & CSP injection, Strangler Fig upstream proxy rules, and free-to-paid cost-KPI guardrails.

### Modified Capabilities

- `seo-social-and-edge-delivery`: Extend edge security header, CSP, `Permissions-Policy`, crawler asset, and `.well-known` delivery requirements from Nginx/Gateway to Vercel Edge.
- `ci-cd-and-object-storage`: Add explicit `django-storages[s3]`/`boto3` packaging, direct-to-R2 presigned upload flow (bypassing 4.5 MB proxy limits), and Neon/Upstash TLS data migration contracts.

## Impact

- **Frontend / Edge**: `frontend/vercel.json` (or repo root `vercel.json`), `frontend/package.json` build scripts for `.well-known` and CSP injection replacing `frontend/docker-entrypoint.d/30-media-csp.sh` and `40-well-known.sh` on Vercel while keeping Docker Compose nginx working.
- **Backend (`backend/`)**: `backend/pyproject.toml` (`django-storages[s3]`, `boto3`), `backend/config/settings.py` (pooled/direct `DATABASE_URL` support, R2 endpoint options), and `backend/apps/catalog/` (presigned upload ticket & finalize endpoints).
- **Mobile (`mobile/`)**: Zero breaking changes; continues calling `https://stackerstash.com/api/v1/*` and `/.well-known/*` seamlessly.
- **Infrastructure & Cost KPI**: Target `$0/mo` preview/pre-commercial tier (Vercel Hobby, Neon Free, Upstash Free, Cloudflare R2 Free) and `~$20/mo` early commercial baseline (Vercel Pro) with automated quota alerts before any overage.
