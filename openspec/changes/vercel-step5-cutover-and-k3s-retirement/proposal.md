# Proposal

## Why

Once all 322 API routes, 20 background jobs, and Cloud Run CV/OCR processing are running in production on Vercel, keeping the legacy Django stack and HomeLab K3s cluster alive indefinitely creates operational split-brain, duplicate secret management, and wasted hardware/DB overhead. Step 5 completes final zero-proxy production cutover, executes a 14-day observability and Cost-KPI soak, runs a real Neon + Cloudflare R2 disaster recovery drill, updates public privacy/subprocessor disclosures and documentation, and cleanly retires the legacy Django/K3s runtime while keeping local dev intact.

## What Changes

- Remove all remaining `LEGACY_API_ORIGIN` proxy rules from `vercel.json` so `100%` of web, API, signed media, and Inngest traffic runs natively on Vercel + Neon + Upstash + Cloudflare R2 + Inngest + Google Cloud Run.
- Execute a **14-day production soak** verifying Web PWA, native iOS/Android (`mobile/`), WebAuthn passkeys, BYOK decryption, Stripe/Apple/Google billing webhooks, Cloud Run CV/OCR, and all `20` Inngest jobs with zero P0/P1 regressions.
- Enforce **Cost-KPI Governance & Upgrade Runbooks** across all 6 cloud services with automated `75%` quota/spend alerts and documented zero-downtime upgrade triggers from Tier 0 (`$0` dev) → Tier 1 (`~$20–$35/mo` early prod) → Tier 2 (`~$50–$100/mo` growth) → Tier 3 (scale/HA).
- Automate scheduled encrypted logical Postgres backups from Neon to an isolated R2 backup bucket/prefix, document Neon Point-in-Time Restore (PITR) and key rotation procedures (`FIELD_ENCRYPTION_KEYS`, `JWT_SIGNING_KEYS`, `MEDIA_SIGNING_KEYS`), and perform and log an actual restore drill in `docs/OPERATIONS_RUNBOOK.md`.
- Update `/privacy` subprocessor disclosures (`frontend/src/data/marketingCatalog.ts`), `README.md`, `openspec/config.yaml`, and CI/repo workflows, then scale down and decommission the HomeLab K3s `stackerstash` Helm release after archiving a `30`-day final Postgres + PVC cold backup.

## Capabilities

### New Capabilities

- `vercel-production-operations`: 14-day full-cutover production soak gate, 6-service Cost-KPI monitoring & upgrade governance, and automated Neon-to-R2 disaster recovery backups.

### Modified Capabilities

- `k3s-deployment`: Define post-cutover K3s Helm retirement criteria, `30`-day cold-snapshot retention, and updated production environment documentation.
- `observability-and-disaster-recovery`: Extend Sentry, structured JSON correlation logging, secret scrubbing, and restore-drill verification to Vercel, Neon, Upstash, Inngest, and Cloud Run.
- `public-marketing-website`: Update `Public subprocessor names match the product` so `/privacy` accurately discloses Vercel, Neon, Upstash, Cloudflare R2, Inngest, and Google Cloud Run alongside existing processors.

## Impact

- **Edge & CI**: `frontend/vercel.json` (zero legacy proxy rules), `.github/workflows/ci.yml` / `release.yml` (retire K3s image release steps once cutover completes, keep Vercel + Cloud Run pipelines).
- **Docs & Privacy**: `frontend/src/data/marketingCatalog.ts`, `docs/OPERATIONS_RUNBOOK.md`, `README.md`, `openspec/config.yaml`.
- **K3s Cluster**: `~/Projects/Personal/HomeLab-Redo/stackerstash` scaled down and uninstalled after 14-day soak + 30-day archive backup verification.
- **Cost KPI**: Locks predictable `$0/mo` preview/dev and `~$20–$35/mo` early production operating cost with automated `75%` alerts and explicit upgrade thresholds.
