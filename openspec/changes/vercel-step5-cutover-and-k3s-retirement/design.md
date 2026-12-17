# Design

## Context

See `proposal.md` for motivation. After Steps 1–4 complete, Vercel serves `frontend/` and `api-ts/` (all 322 routes), Inngest runs all 20 scheduled + 4 async jobs, Cloud Run handles CV/OCR, Neon holds Postgres, Upstash holds Redis, and Cloudflare R2 holds media. Step 5 removes the final Strangler Fig fallback to Django, validates production resilience and Cost-KPI governance over a 14-day soak, performs a real Neon + R2 disaster recovery drill, aligns public `/privacy` subprocessor disclosures, and safely retires HomeLab K3s.

## Goals / Non-Goals

**Goals:**
- Achieve `0%` traffic routed to `LEGACY_API_ORIGIN` with verified parity across Web, iOS/Android `mobile/`, billing, passkeys, and background jobs.
- Establish concrete Cost-KPI governance so early production stays around `$0–$35/mo` and scales predictably on demand without architectural changes.
- Verify real backup/restore capability on Neon + R2 before deleting K3s workloads.
- Keep local SQLite / Docker Compose dev workflows working cleanly.

**Non-Goals:**
- Adding new collector product features (all functional parity was delivered in Steps 1–4).

## Decisions

1. **14-Day Zero-Proxy Soak Before K3s Uninstall**
   - **Choice**: Keep K3s `stackerstash` pods scaled to `0` (or warm-standby read-only) during a 14-day soak after removing `LEGACY_API_ORIGIN` from `vercel.json`, then keep final Postgres + PVC dumps for `30` days after `helm uninstall`.
   - **Rationale**: Eliminates irreversible cutover anxiety across monthly/weekly Inngest jobs, Stripe renewal webhooks, and mobile app versions in the wild.

2. **Full Cost-KPI Tier Governance Matrix**
   | Tier | Monthly Cost | Services & Settings | When to Upgrade |
   | :--- | :--- | :--- | :--- |
   | **Tier 0 (Dev / Preview / Non-Commercial)** | **\$0 / mo** | Vercel Hobby, Neon Free (100 CU-hr), Upstash Free (500k cmds), R2 Free (10 GB), Inngest Free (50k–100k runs), Cloud Run Free (`min-instances=0`), `SCALE_MODE=free` | Before launching commercial paid SaaS billing or hitting `75%` of any free quota |
   | **Tier 1 (Early Commercial Prod)** | **~\$20 – \$35 / mo** | Vercel Pro (\$20/mo), Neon Free/Launch (\$0–\$15), Upstash Free/\$10 Fixed, R2 Free (<\$1), Inngest Free, Cloud Run Free (`min-instances=0`), `SCALE_MODE=free` or `balanced` | Upgrade Neon when CU-hrs > 80/mo or PITR > 24h needed; Upstash when > 375k cmds/mo |
   | **Tier 2 (Growing Production)** | **~\$50 – \$100 / mo** | Vercel Pro (\$20), Neon Launch (~\$19–\$35), Upstash \$10 Fixed, R2 (~\$1–\$3), Inngest Free/\$25, Cloud Run `min-instances=1` (~\$15–\$20) or `0`, `SCALE_MODE=always_on` | Toggle `SCALE_MODE=always_on` for 5m crons & `min-instances=1` for sub-second CV/OCR |
   | **Tier 3 (Scale / HA)** | **\$130 – \$250+ / mo** | Vercel Pro + usage, Neon Scale (read replicas / longer PITR), Upstash Pro, R2, Inngest Pro, Cloud Run multi-instance autoscale | Triggered automatically by paying subscriber growth |

3. **Encrypted Logical Backup to Isolated R2 Bucket + Neon PITR**
   - **Choice**: Run a daily/weekly GitHub Actions or Inngest-triggered encrypted `pg_dump` uploaded to a separate R2 backup bucket/prefix (separate IAM token with write-only/versioned object lock where possible), paired with Neon's built-in PITR branch restore.
   - **Rationale**: Protects against both accidental user/admin deletion (Neon PITR) and account-level failure (independent R2 encrypted backup).

## Risks / Trade-offs

- **Risk**: Hidden legacy dependency on K3s Postgres or Django admin (`/super-admin/`) discovered after uninstall → **Mitigation**: Audit all `/super-admin/` operator workflows against the React Global Admin Portal (`/admin`) + Drizzle Studio before uninstall, and retain encrypted Postgres + media archives for `30` days.
- **Risk**: Unbounded Vercel/Neon/Cloud Run usage spike from bot traffic or abusive Vision scans → **Mitigation**: Keep Upstash sliding-window rate limits, Cloud Run `max-instances=5` cap, platform Gemini monthly quotas, and Vercel spend-management caps enabled.

## Migration Plan

1. Verify `vercel.json` contains zero `LEGACY_API_ORIGIN` routes and audit `/admin` completeness vs `/super-admin/`.
2. Monitor 14-day soak telemetry (Sentry, Vercel analytics, Inngest run history, Cloud Run metrics, and 6-service Cost-KPI dashboard).
3. Configure automated Neon -> R2 encrypted backups and execute + log a real staging restore drill in `docs/OPERATIONS_RUNBOOK.md`.
4. Update `frontend/src/data/marketingCatalog.ts` (`/privacy` subprocessors), `README.md`, `openspec/config.yaml`, and CI workflows.
5. Export final K3s Postgres + PVC cold backups (`30`-day retention), uninstall K3s `stackerstash` Helm release, and run `openspec validate --all --strict`.
