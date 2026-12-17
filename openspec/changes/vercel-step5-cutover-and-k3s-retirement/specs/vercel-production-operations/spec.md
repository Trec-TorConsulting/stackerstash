# Spec Delta

## Purpose

Defines final production cutover acceptance criteria, 14-day soak verification, 6-service Cost-KPI quota governance and upgrade triggers, and automated Neon-to-R2 disaster recovery operations for Stacker Stash on Vercel.

## ADDED Requirements

### Requirement: Zero-legacy-proxy production cutover and 14-day soak gate
Production `vercel.json` SHALL route `0%` of traffic to `LEGACY_API_ORIGIN`, and the platform SHALL complete a `14`-day soak period verifying zero P0/P1 regressions across Web PWA, native iOS/Android `mobile/` clients, WebAuthn passkeys, MultiFernet BYOK decryption, Stripe/Apple/Google billing webhooks, Cloud Run CV/OCR, and all `20` Inngest scheduled jobs before legacy K3s infrastructure is retired.

#### Scenario: Full-platform soak validates end-to-end parity
- **WHEN** `14` consecutive days pass after removing `LEGACY_API_ORIGIN` from `vercel.json`
- **THEN** all `20` Inngest jobs, native mobile clients, passkey logins, billing webhooks, and CV/OCR pipelines show zero unresolved P0/P1 errors

### Requirement: Six-service Cost-KPI monitoring and zero-rewrite upgrade matrix
Operators SHALL maintain automated billing and `75%` free/base quota warning alerts across Vercel, Neon, Upstash, Cloudflare R2, Inngest, and Google Cloud Run alongside documented Tier 0 (`$0`) -> Tier 1 (`~$20–$35/mo`) -> Tier 2 (`~$50–$100/mo`) -> Tier 3 upgrade triggers requiring only plan/env changes (`SCALE_MODE`, `min-instances`).

#### Scenario: Quota alert triggers clean single-service upgrade
- **WHEN** Neon compute hours, Upstash commands, R2 storage, Inngest runs, or Cloud Run vCPU-seconds reach `75%` of the active tier
- **THEN** the operator receives an alert identifying the exact threshold and upgrades only that service via dashboard/env config without application re-architecture

### Requirement: Automated encrypted Neon-to-R2 disaster recovery backups
An automated scheduled workflow SHALL export encrypted logical PostgreSQL backups from Neon to an isolated Cloudflare R2 backup prefix/bucket with lifecycle retention, complemented by documented Neon Point-in-Time Restore (PITR) and cryptographic key rotation (`FIELD_ENCRYPTION_KEYS`, `JWT_SIGNING_KEYS`, `MEDIA_SIGNING_KEYS`) runbooks.

#### Scenario: Scheduled Postgres backup lands encrypted in isolated R2 bucket
- **WHEN** the daily backup schedule executes
- **THEN** an encrypted Neon logical dump is written to the dedicated R2 backup bucket/prefix outside the public media bucket and passes integrity verification
