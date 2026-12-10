## Context

`canIdentifyFiles` in `frontend/src/pages/ScanAddPage.tsx` already treats `COIN`, `SLAB`, and `PAPER` as two-sided for identification. The banner gate `needsFrontBack` covered only `COIN` and `PAPER`, so single-sided Slabs were held back from auto-identify with no visible reason. The Identify and Save gates key off `missingRequiredSides`, which derives from `needsFrontBack`.

## Decisions

- **Make the banner gate match the identify hold, not the reverse.** Adding `SLAB` to `needsFrontBack` makes the prompt, the Identify gate, and the Save gate agree with `canIdentifyFiles`. The alternative of dropping `SLAB` from the identify hold would undo the intent of `45bdce2`.
- **Additive subprocessor rows.** OpenAI and Anthropic rows are added beside the existing AI rows and do not touch the `HomeLab` row that `fix-production-edge-media-and-trust` replaces, so the two changes do not conflict in the same lines.
- **Keep semver tags in the deploy recipe.** The chart pins `image:` tags in `values.yaml`, so the recipe requires bumping them. The `sha-<git_sha>` scheme belongs to the in-flight change and can replace `$TAG` later without changing this structure.
- **Use `--rollback-on-failure`.** Helm 4 deprecates `--atomic` in favor of this flag, which also makes Helm wait for readiness.

## Risks

- A single-sided Slab upload now needs a Back photo or a Skip Back click before Identify. This is the same flow Coins and Paper Notes already have, and Skip Back is one click.
- The public subprocessor page changes only after the frontend is redeployed.
