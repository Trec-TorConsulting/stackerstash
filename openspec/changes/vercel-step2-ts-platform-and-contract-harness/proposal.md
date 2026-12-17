# Proposal

## Why

Rewriting 322 Django API routes into TypeScript without an automated schema, crypto, and HTTP contract foundation risks silently breaking existing users' passwords, encrypted BYOK vault keys, signed media URLs, and native iOS/Android mobile clients. Step 2 establishes the same-repo TypeScript backend (`api-ts/`) on Vercel Fluid Compute, mirrors all 93 Neon Postgres tables in Drizzle ORM, proves bit-for-bit cryptographic parity with Django, and locks an automated dual-target black-box contract & OWASP test harness before any production route migrates.

## What Changes

- Scaffold a pnpm/Turborepo TypeScript workspace alongside `backend/`, `frontend/`, and `mobile/`: `api-ts/` (Hono + `@hono/zod-openapi` on Vercel Fluid Compute), `packages/db` (Drizzle ORM over `@neondatabase/serverless`), `packages/crypto`, `packages/contracts`, and `packages/domain`.
- Introspect and map all **93 PostgreSQL models** across all 17 Django apps in `packages/db` with zero destructive table/column changes so Django and `api-ts/` can safely share the exact same Neon database during incremental Strangler Fig cutover.
- Implement and golden-vector-verify bit-for-bit cryptographic parity in `packages/crypto`: Django `pbkdf2_sha256` password hashes, `MultiFernet` AES-128-CBC + HMAC-SHA256 BYOK/seller-ID encryption, `HS256` JWTs with `kid` key rotation (`JWT_SIGNING_KEYS`), and `stackerstash.media.v2` coarse-bucket HMAC-SHA256 media URL signing/verification.
- Replicate exact `backend/config/api.py` middleware, trailing-slash normalization, exception codes (`429`, `402`, `409`), security headers, correlation IDs, log secret redaction, Upstash REST rate limiting, and DNS-pinned SSRF-safe HTTP client (`safeHttp`).
- Export the complete OpenAPI 3.1 contract from Django Ninja and build a dual-target black-box HTTP contract harness (`CONTRACT_TARGET=django|ts`) plus TypeScript OWASP Top 10 & `100%` coverage gates integrated into `scripts/security_and_coverage.sh` and CI.

## Capabilities

### New Capabilities

- `typescript-api-foundation`: Same-repo TypeScript Hono API on Vercel Fluid Compute, 93-table Drizzle ORM Neon schema, bit-for-bit Django crypto parity, API middleware/exception contract, and SSRF/rate-limit security layer.
- `api-contract-verification-harness`: Automated OpenAPI 3.1 snapshot contract from Django Ninja, dual-target black-box HTTP verification (`django` vs `ts`), shadow response diffing, and cross-runtime cryptographic golden vectors.

### Modified Capabilities

- `quality-and-security-assurance`: Extend `100%` line/statement/function coverage gates, dependency audit, TypeScript typecheck/lint, and automated OWASP Top 10 regression verification to `api-ts/` and `packages/*`.

## Impact

- **New Workspace Modules**: `pnpm-workspace.yaml`, `turbo.json`, `api-ts/`, `packages/db/`, `packages/crypto/`, `packages/contracts/`, `packages/domain/`.
- **CI & Verification**: `.github/workflows/ci.yml` and `scripts/security_and_coverage.sh` run TypeScript checks alongside existing Python/Frontend/Mobile gates.
- **Database & Auth Compatibility**: Zero password resets, zero BYOK re-entry, and zero schema breakage on Neon during Strangler Fig coexistence.
- **Cost KPI**: `$0/mo` incremental infrastructure cost (serverless TypeScript functions bundle far below Vercel limits without Python/OpenCV; Neon branching provides `$0` ephemeral test/preview DBs; Upstash REST avoids persistent TCP pools).
