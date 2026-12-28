# Design

## Approach
Expand `varieties_and_errors.csv` with concise, original clean-room diagnostic prompts for standard public attribution identifiers (VAM, Overton, Sheldon, FS, CONECA, Error-Ref). Never copy copyrighted photographs or prose. Sync die-marker overlay JSON to `frontend/src/data/` and `mobile/src/data/` if duplicated there. Build `sync_cert_populations.py` wrapping the existing `confirm_slab_item_certification()` helper with `--dry-run`, `--limit`, `--workspace-id`, `--force`, and polite throttling (`--sleep-ms`) so operators can safely backfill population counts whenever live grader tokens are configured.
