# Design

## Context

See `proposal.md` for motivation. Stacker Stash currently has `57,201` LOC of Django Python across `17` apps, `93` models, and `322` routes, plus `18,977` LOC in `mobile/` pinned to `https://stackerstash.com/api/v1/*`. To migrate safely over several weeks without forcing users to re-register, re-enter encrypted BYOK keys, or upgrade their mobile apps before they are ready, Step 2 builds the shared TypeScript runtime, Drizzle database layer, cryptographic compatibility layer, and black-box verification harness *before* routing production traffic to `api-ts/`.

## Goals / Non-Goals

**Goals:**
- Same-repo pnpm/Turborepo workspace (`api-ts/`, `packages/db`, `packages/crypto`, `packages/contracts`, `packages/domain`) compatible with Vercel Fluid Compute.
- Non-destructive Drizzle ORM mapping of all `93` Django PostgreSQL tables so Django and `api-ts/` can share Neon simultaneously during Step 3.
- Bit-for-bit Python/Node compatibility for PBKDF2, MultiFernet, HS256 `kid` JWTs, and `stackerstash.media.v2` signed URLs.
- Automated OpenAPI 3.1 contract snapshot + dual-target black-box harness (`CONTRACT_TARGET=django|ts`) + `100%` coverage + OWASP Top 10 regression suite.

**Non-Goals:**
- Migrating business endpoints across all 17 Django apps (covered in Step 3).
- Replacing `image_processing.py` or `ocr.py` (covered in Step 4).
- Modifying `frontend/` UI pages beyond Step 1 edge wiring.

## Decisions

1. **Hono + `@hono/zod-openapi` on Vercel Fluid Compute (vs. Next.js App Router API Routes)**
   - **Choice**: Use Hono mounted in `api-ts/` (`api/v1/[[...route]].ts` Vercel entry) with `@hono/zod-openapi`.
   - **Rationale**: Lightweight (`< 1 MB`), zero Next.js framework tax, native OpenAPI 3.1 generation to diff directly against Django Ninja's OpenAPI snapshot, works cleanly alongside the existing `frontend/` Vite SPA, and executes identically in local Vitest/Node and Vercel Fluid Compute.
   - **Alternative rejected**: Express/Fastify (heavier serverless adapter ceremony) or Next.js rewrite (unnecessary coupling since `frontend/` stays Vite).

2. **Drizzle ORM + `@neondatabase/serverless` HTTP/Pool Driver (vs. Prisma)**
   - **Choice**: Drizzle ORM generated/verified against Neon introspection of the `93` Django tables.
   - **Rationale**: Zero Rust binary engine bloat, near-zero cold start in serverless functions, exact SQL control for existing Django `uuid`/numeric/JSONB columns, and `$0` scale-to-zero friendly HTTP/WebSocket pooling via `@neondatabase/serverless`.
   - **Alternative rejected**: Prisma (heavy query-engine binary, slower cold starts, invasive schema opinions against existing Django table/index names).

3. **Zero-Dependency Node `crypto` for Django Crypto Parity**
   - **Choice**: Implement `pbkdf2_sha256` (`node:crypto.pbkdf2`), `MultiFernet` (AES-128-CBC + HMAC-SHA256 + 64-bit big-endian timestamp + `0x80` version byte, URL-safe base64), `HS256` JWT (`jose` or `node:crypto`), and `media.v2` HMAC in `packages/crypto` with no native addons.
   - **Rationale**: Guarantees zero Python dependency while decrypting every existing vault BYOK key and dealer ID blob on Neon.

4. **Upstash REST Client (`@upstash/redis`) for Rate Limiting & Cache**
   - **Choice**: Use HTTP-based `@upstash/redis` in serverless functions (with a thin adapter interface allowing local in-memory mock during unit/Vitest runs, just like Django's `LocMemCache` under pytest).
   - **Rationale**: Avoids persistent TCP Redis socket leaks across serverless invocations and fits Upstash's `$0` 500k commands/mo free tier cleanly.

5. **Cost-KPI Design Check (Step 2)**
   - All Step 2 development and CI tests run on local/ephemeral Neon branches (`$0`) or in-memory/Docker Postgres (`$0`) — **$0/mo** incremental production spend.

## Risks / Trade-offs

- **Risk**: Subtle Drizzle vs. Django ORM serialization differences (e.g., `Decimal` strings vs numbers, `DateTime` ISO precision with `Z` vs `+00:00`, `UUID` casing, trailing slash behavior) break `mobile/` or `frontend/` → **Mitigation**: Lock exact JSON serialization conventions in `packages/contracts` Zod schemas and enforce them via `CONTRACT_TARGET=django|ts` golden response comparisons before flipping any slice.
- **Risk**: Node `fetch()` does not natively expose socket-level IP pinning to prevent DNS-rebinding TOCTOU SSRF → **Mitigation**: Implement `safeHttp` using Node `undici` custom `lookup` / `connect` dispatcher (or `http`/`https` custom `lookup`) that validates every resolved IP (`isGlobalUnicast` / non-private / non-CGNAT / non-link-local / non-`::ffff:` mapped) at connection time and disables automatic redirects (`redirect: 'manual'`), re-validating every hop.
- **Risk**: Maintaining 93-table schema drift between Django migrations and Drizzle during Strangler Fig → **Mitigation**: Django remains schema-migration owner until Step 5; CI runs a Drizzle introspection parity check against migrated Postgres on every PR touching `backend/**/migrations/**` or `packages/db/**`.

## Migration Plan

1. Initialize pnpm workspaces and `tsconfig` base without modifying `frontend/` or `mobile/` build behavior.
2. Export `openapi.snapshot.json` and crypto golden vectors from Django (`backend/`).
3. Generate and verify `packages/db` Drizzle schema against a Neon staging branch migrated by Django.
4. Implement `packages/crypto`, `api-ts/` core middleware, error handlers, `safeHttp`, and Upstash rate limiter with `100%` Vitest coverage and OWASP regression tests.
5. Wire `CONTRACT_TARGET=django|ts` black-box suite and `scripts/security_and_coverage.sh` CI job; verify all checks pass on PR before Step 3 slices begin.
