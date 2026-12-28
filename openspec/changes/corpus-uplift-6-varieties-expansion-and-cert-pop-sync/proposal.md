# Proposal

## Why
`varieties_and_errors.csv` has 168 rows (only 41 VAM, 6 Overton, 7 Sheldon), missing most VAM Top 100 / Hot 50 / Hit List 40 varieties and major Overton/Sheldon/FS attributions. Additionally, graded slabs have no dedicated batch management command to backfill `cert_population` counts safely.

## What Changes
- Expand `data/corpus/varieties_and_errors.csv` from 168 to 420+ clean-room collector attributions (Morgan/Peace VAM Top 100 / Hot 50 / Hit List 40, Overton Capped Bust Halves, Sheldon Large Cents, FS Cherrypickers' across U.S. series, and Error-Ref striking/planchet/die errors).
- Expand `data/corpus/die_marker_overlays.json` to 30+ key dates & varieties.
- Add rate-limited, idempotent management command `backend/apps/catalog/management/commands/sync_cert_populations.py` (`--workspace-id`, `--limit`, `--dry-run`, `--force`) to backfill slab `cert_population` / `cert_verification_status` and roll up counts onto `StaticNumismaticSpec`.

## Capabilities
### Modified Capabilities
- `variety-error-triage`: Expanded 420+ attribution catalog and 30+ die marker overlays.
- `slab-cert-verification`: Batch rate-limited `sync_cert_populations` command with rollup to `StaticNumismaticSpec`.

## Impact
- `data/corpus/varieties_and_errors.csv`
- `data/corpus/die_marker_overlays.json`
- `backend/apps/catalog/management/commands/sync_cert_populations.py`
