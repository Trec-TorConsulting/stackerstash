# Spec Delta

## ADDED Requirements

### Requirement: Safe post-cutover K3s Helm retirement and 30-day cold archive
After the Vercel platform completes its `14`-day soak gate and at least one verified Neon + R2 restore drill succeeds, operators SHALL capture a final read-only Postgres dump and Longhorn PVC archive retained for `>= 30` days before scaling down and uninstalling the HomeLab K3s `stackerstash` Helm release, and SHALL update `README.md` and `openspec/config.yaml` to designate Vercel as production while keeping local SQLite/Docker Compose dev supported.

#### Scenario: Legacy K3s release retired without data loss risk
- **WHEN** the `14`-day Vercel soak and restore drill pass
- **THEN** the operator archives final K3s Postgres/PVC snapshots for `30` days, uninstalls the K3s release, and updates repository docs to reflect Vercel production while local Compose remains intact
