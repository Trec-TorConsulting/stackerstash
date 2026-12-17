# Spec Delta

## ADDED Requirements

### Requirement: Cloud-native observability across Vercel, Inngest, and Cloud Run
The production stack SHALL report errors to Sentry from `frontend/`, `api-ts/`, `services/cv-ocr/`, and `mobile/` (scrubbing tokens, cookies, and BYOK keys), emit structured JSON correlation logs (`request_id`, `user_id`, `workspace_id`) via Vercel log drains and Cloud Run logging, and expose internal-only operational health/metrics covering spot age, Inngest failure rate, CV/OCR cold-start/p95 latency, Neon, and Upstash status.

#### Scenario: API and CV/OCR errors trace across services without leaking secrets
- **WHEN** an unhandled error or slow request occurs across `api-ts/` and `services/cv-ocr/`
- **THEN** Sentry and structured JSON logs link both spans via `request_id` while scrubbing `Authorization`, cookies, and BYOK keys

### Requirement: Verified Neon and Cloudflare R2 restore drill log
`docs/OPERATIONS_RUNBOOK.md` SHALL document Neon PITR/logical-dump and Cloudflare R2 media restore commands and record an actual post-cutover restore drill execution (never containing fabricated rows) before retiring legacy K3s infrastructure.

#### Scenario: Operator verifies Neon and R2 recovery in staging drill
- **WHEN** the operator executes the documented restore drill into an isolated Neon branch and test R2 prefix
- **THEN** row counts, Fernet BYOK decryption, and signed media rendering succeed and the real drill date/outcome is recorded in `docs/OPERATIONS_RUNBOOK.md`
