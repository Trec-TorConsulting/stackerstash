# Tasks

## 1. Monorepo & Vercel Fluid Compute API Scaffold

- [ ] 1.1 Create root `pnpm-workspace.yaml`, `turbo.json`, shared `tsconfig.base.json`, and workspace skeletons for `api-ts/`, `packages/db`, `packages/crypto`, `packages/contracts`, and `packages/domain` without breaking existing `frontend/` or `mobile/` npm scripts; verify `pnpm install` and `turbo run typecheck` succeed cleanly.
- [ ] 1.2 Scaffold `api-ts/` with Hono + `@hono/zod-openapi` and a Vercel Fluid Compute entrypoint (`/api/v1/[[...route]]`) plus local dev server; verify `api-ts` boots locally, responds on `/healthz`, and bundles under `10 MB` (well below Vercel's `250 MB` limit).

## 2. Drizzle ORM 93-Table Neon Schema Parity

- [ ] 2.1 Introspect a freshly migrated Neon staging database (`93` Django tables across all `17` apps) into `packages/db/src/schema/` organized by domain module, preserving exact table names, column types, `Decimal`/JSONB handling, indexes, and foreign keys; verify `drizzle-kit` schema check reports zero drift against Django's migrated Postgres catalog.
- [ ] 2.2 Add `@neondatabase/serverless` client factory (with test/local Postgres compatibility for CI) and write integration tests verifying read/write compatibility with Django-created rows across core tables (`accounts_user`, `accounts_workspace`, `catalog_item`, `catalog_itemphoto`, `accounts_providercredential`).

## 3. Bit-for-Bit Cryptographic Parity (`packages/crypto`)

- [ ] 3.1 Generate cross-runtime cryptographic golden-vector fixtures from `backend/` covering `pbkdf2_sha256` hashes, `MultiFernet` string and binary ciphertexts across rotated keys, `HS256` `kid` JWTs, and `stackerstash.media.v2` signed URLs; verify generator script runs deterministically.
- [ ] 3.2 Implement `pbkdf2_sha256` verifier/hasher and `MultiFernet` encrypt/decrypt/rotate + startup key validation in `packages/crypto`; verify `100%` Vitest coverage and zero-mismatch passes against all Python golden vectors.
- [ ] 3.3 Implement `HS256` `kid` JWT signing/verification (`15m` access / `30d` refresh rotation) and `stackerstash.media.v2` signed media URL generation/verification (including `media_key_version` lookup and traversal guards) in `packages/crypto`; verify `100%` Vitest coverage and bidirectional Python/Node token & media-URL interoperability.

## 4. Core Middleware, Error Contract, SSRF & Rate Limiting

- [ ] 4.1 Implement `api-ts/` middleware matching `backend/config/api.py`: trailing-slash normalization for the `9` legacy prefixes, production `404` gating for `/api/v1/docs` & `/openapi.json`, API security headers (`CSP`, `Permissions-Policy`, `Cache-Control: no-store`, `X-Robots-Tag`), `X-Request-ID` correlation, secret-redacting JSON logger, and `402`/`409`/`429` domain exception mappers; verify Vitest suite covers every header and error shape at `100%` coverage.
- [ ] 4.2 Implement `safeHttp` DNS-pinned SSRF guard (via `undici` custom `lookup` validating public IPs across redirects, capping OLLAMA at `2 MB` and CSV remote images at `5 MB`) and Upstash REST sliding-window rate limiter with `TRUSTED_PROXY_CIDRS` IP parsing; verify unit + adversarial SSRF/XFF tests pass at `100%` coverage.

## 5. OpenAPI 3.1 Contract Snapshot & Dual-Target Harness

- [ ] 5.1 Add script exporting Django Ninja's complete `/api/v1/openapi.json` (`322` routes) into `packages/contracts/openapi.snapshot.json` plus a Zod/OpenAPI parity checker comparing `api-ts/` route definitions against the snapshot; verify the snapshot contains all `29` router prefixes and `322` routes.
- [ ] 5.2 Build the black-box HTTP contract harness (`CONTRACT_TARGET=django|ts`) with shared auth/workspace/RBAC test helpers and shadow-response comparison tooling; verify the baseline health/public/error contract suite passes identically against `CONTRACT_TARGET=django` and `CONTRACT_TARGET=ts`.

## 6. CI, OWASP Regression & 100% Coverage Gate Integration

- [ ] 6.1 Port OWASP Top 10 security regression assertions (`A01`–`A10`, matching `backend/tests/test_security_owasp.py`) into `api-ts/` Vitest security tests and verify all adversarial checks pass at `100%` line/statement/function (`>=90%` branch) coverage.
- [ ] 6.2 Wire TypeScript typecheck, lint, `npm audit --audit-level=high`, `100%` coverage Vitest, Drizzle schema parity check, and OpenAPI contract check into `scripts/security_and_coverage.sh` and `.github/workflows/ci.yml`; verify the full CI gate executes cleanly end-to-end.
