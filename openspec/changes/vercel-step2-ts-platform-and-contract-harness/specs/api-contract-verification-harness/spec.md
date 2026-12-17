# Spec Delta

## Purpose

Provides an automated OpenAPI 3.1 contract snapshot from Django Ninja and a dual-target black-box HTTP verification harness so every TypeScript API slice proves full behavioral parity before production traffic shifts.

## ADDED Requirements

### Requirement: Automated OpenAPI 3.1 contract snapshot from Django
The repository SHALL include a repeatable generator script exporting Django Ninja's complete `/api/v1/openapi.json` schema (covering all `322` endpoints, request/response models, status codes, and headers) into `packages/contracts/openapi.snapshot.json` and verifying TypeScript OpenAPI parity in CI.

#### Scenario: OpenAPI schema drift detected automatically
- **WHEN** a TypeScript route in `api-ts/` changes a path, method, field name, status code, or required parameter compared to `openapi.snapshot.json`
- **THEN** the contract check fails and reports the exact endpoint and schema mismatch

### Requirement: Dual-target black-box HTTP contract test harness
The project SHALL provide a black-box HTTP test suite configurable via `CONTRACT_TARGET=django|ts` that executes identical end-to-end API assertions (auth, RBAC, headers, validation errors, pagination, and domain workflows) against either the Django backend or `api-ts/`, plus read-only shadow-response comparison tooling.

#### Scenario: Identical contract suite passes against both Django and TypeScript targets
- **WHEN** the contract harness runs for a completed domain slice with `CONTRACT_TARGET=django` and `CONTRACT_TARGET=ts`
- **THEN** both backends produce matching HTTP status codes, JSON shapes, security headers, and error codes across every test case

### Requirement: Cross-runtime cryptographic golden-vector suite
The repository SHALL include generated golden-vector fixtures produced by Python (`backend/`) covering `pbkdf2_sha256` hashes, `MultiFernet` ciphertexts (rotated keys + binary blobs), `HS256` `kid` JWTs, and `stackerstash.media.v2` signed URLs, verified deterministically by Node Vitest tests in `packages/crypto`.

#### Scenario: Python and Node crypto implementations stay locked
- **WHEN** `packages/crypto` tests execute in CI
- **THEN** every Python-generated golden vector decrypts/verifies in Node and Node-generated outputs verify in Python
