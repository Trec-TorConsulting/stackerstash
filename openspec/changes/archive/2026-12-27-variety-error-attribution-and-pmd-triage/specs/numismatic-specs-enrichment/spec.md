# Spec Delta

## ADDED Requirements

### Requirement: Attribution enrichment preserves Sheldon, CONECA, and PMD classifications
Static enrichment and grading-variety patch endpoints SHALL populate `sheldon_number`, `coneca_number`, `error_classification`, `pmd_type`, and `attribution_status` when deterministically known, SHALL normalize all catalog codes, and SHALL never overwrite a `USER`-locked attribution or `PMD_RULED_OUT` status.

#### Scenario: Auto-enrichment respects user PMD ruling
- **WHEN** a user has ruled out a coin's doubling as `MACHINE_DOUBLING` (`attribution_status = PMD_RULED_OUT`, `USER` provenance) and workspace re-hydration runs
- **THEN** the item retains `PMD_RULED_OUT`, `MACHINE_DOUBLING`, and empty `fs_number`
