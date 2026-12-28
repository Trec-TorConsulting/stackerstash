# Spec Delta

## ADDED Requirements

### Requirement: Batch rate-limited slab cert-population sync command
The backend SHALL provide an idempotent `sync_cert_populations` Django management command supporting `--workspace-id`, `--limit`, `--dry-run`, `--force`, and `--sleep-ms` that confirms unverified/stale graded slabs via `confirm_slab_item_certification()` and rolls up population figures onto `StaticNumismaticSpec`.

#### Scenario: Dry-run reports eligible slabs without network mutations
- **WHEN** an operator runs `manage.py sync_cert_populations --dry-run`
- **THEN** the command prints the count of eligible graded slabs and exits cleanly without modifying the database
