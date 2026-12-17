# Tasks

## 1. Final Proxy Removal & Pre-Decommission Parity Audit

- [ ] 1.1 Remove all remaining `LEGACY_API_ORIGIN` rewrites from `frontend/vercel.json` (plus any `/super-admin/` proxy) after confirming all `322` routes and Global Admin (`/admin`) workflows run natively on `api-ts/`; verify `frontend/vercel.json` tests pass and zero requests hit legacy Django.
- [ ] 1.2 Run full cross-client verification checklist: Web PWA offline/online sync, native iOS & Android (`mobile/`) full test + device smoke build, WebAuthn passkeys, MultiFernet BYOK key decryption/rotation, Stripe/Apple/Google webhooks, Cloud Run CV/OCR, and all `20` Inngest scheduled jobs.

## 2. 14-Day Production Soak & Cost-KPI Governance

- [ ] 2.1 Monitor production across a continuous `14`-day soak via Sentry (`frontend`, `api-ts`, `services/cv-ocr`, `mobile`), structured JSON log drains, and internal health/metrics checks; verify zero unresolved P0/P1 regressions across the soak window.
- [ ] 2.2 Verify `75%` billing/quota alerts and hard concurrency/spend caps across all `6` services (Vercel, Neon, Upstash, Cloudflare R2, Inngest, Google Cloud Run) and record actual Step 5 monthly spend against the Tier 0/1/2 Cost-KPI matrix in `docs/OPERATIONS_RUNBOOK.md`.

## 3. Automated Backups & Real Disaster Recovery Drill

- [ ] 3.1 Automate encrypted logical Neon PostgreSQL backups to an isolated Cloudflare R2 backup bucket/prefix with lifecycle retention, and document Neon PITR, R2 restore, and `FIELD_ENCRYPTION_KEYS`/`JWT_SIGNING_KEYS`/`MEDIA_SIGNING_KEYS` rotation procedures in `docs/OPERATIONS_RUNBOOK.md`.
- [ ] 3.2 Execute an actual staging restore drill from the Neon backup + R2 media archive into a fresh Neon branch, verify row counts, BYOK decryption, and signed media rendering, and record the real drill date/operator/result in `docs/OPERATIONS_RUNBOOK.md`.

## 4. Public Subprocessor Disclosures, Docs & CI Alignment

- [ ] 4.1 Update `frontend/src/data/marketingCatalog.ts` so `/privacy` accurately lists Vercel, Neon, Upstash, Cloudflare R2, Inngest, Google Cloud Run, Stripe, Resend, Cloudflare Web Analytics, optional Sentry, optional Platform Gemini, and customer BYOK providers (zero `HomeLab` references); verify `marketingSeo.test.tsx` passes at `100%` coverage.
- [ ] 4.2 Update `README.md`, `openspec/config.yaml`, `.github/workflows/ci.yml`, and `scripts/security_and_coverage.sh` to reflect Vercel production hosting alongside local SQLite/Docker Compose dev; verify `bash scripts/security_and_coverage.sh` passes cleanly.

## 5. Legacy K3s & Django Retirement

- [ ] 5.1 Capture and encrypt final K3s PostgreSQL dump and Longhorn media PVC snapshots with `30`-day retention verification, then scale down and uninstall the HomeLab K3s `stackerstash` Helm release.
- [ ] 5.2 Run final `openspec validate --all --strict` and verify all production endpoints, mobile clients, and Inngest schedules remain green post-decommission.
