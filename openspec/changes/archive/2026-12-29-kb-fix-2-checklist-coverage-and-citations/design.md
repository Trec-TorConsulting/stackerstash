# Design: Replace row-count floors with checklists and citations

## Context

`COVERAGE_THRESHOLDS` in `reference_sync.py` gates each domain on `min_rows`. CSV rows carry only `source_name` and `license`, and several labels are wrong, such as `BEP_PD` on non-US notes and `ANS_NOMISMA_CC_BY_SA` on modern bullion.

## Goals / Non-Goals

**Goals:**

- Give later content changes one mechanism for stating what "done" means.
- Keep the trusted core available while risky classes are reviewed.

**Non-Goals:**

- Full per-field provenance and license enforcement (`kb-foundation-1-canonical-corpus`).

## Decisions

### 1. Checklists as versioned files

`data/corpus/checklists/<domain>/<name>.csv` with natural key, optional expected values and citation, plus a header declaring required or target. Files are reviewable in pull requests, unlike assertions scattered through tests.

### 2. Initial required set

Seed required checklists from facts confirmed in the audit and from records that existing specs name. Put everything else on target checklists so the purge does not block releases.

### 3. Citation columns now

Add `citation_publisher` and `citation_locator` to each table and pack record. These become the base of the provenance model.

### 4. Quarantine outside the build

Hold unreviewed rows in `data/corpus/quarantine/`, which the compiler ignores. A status flag inside published tables is easier to leak.

### 5. Sample review

Check at least 30 records or 10 percent per dataset, whichever is larger, and withhold above a 5 percent error rate.

## Risks / Trade-offs

- **Existing spec examples are withheld** → Review those records first so their scenarios keep passing.
- **Review effort stalls** → Prioritize by how often users hold the item.
- **Citations to sites whose terms forbid reuse** → Cite the primary source where one exists and store facts only.

## Migration Plan

1. Add the checklist evaluator and citation columns.
2. Review records named in existing specs, then quarantine the rest of the high-risk classes.
3. Switch tests and coverage status in the same release as the purge. Rollback reverts both changes together.
