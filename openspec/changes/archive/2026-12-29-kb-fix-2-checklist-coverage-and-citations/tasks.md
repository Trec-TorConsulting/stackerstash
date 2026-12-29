# Tasks

## 1. Checklists

- [x] 1.1 Add the checklist format and evaluator to `scripts/compile_static_corpus.py` and verify tests cover missing, failing, required and target cases.
- [x] 1.2 Author initial required checklists for each domain and verify `make compile-corpus` passes.
- [x] 1.3 Replace `COVERAGE_THRESHOLDS` with checklist results in `get_reference_coverage_status` and verify the `/coverage` API test.
- [x] 1.4 Document checklist authoring in `docs/corpus-checklists.md` and verify its example builds.

## 2. Citations

- [x] 2.1 Add citation columns to corpus tables and packs and verify the compiler rejects missing and misattributed citations.
- [x] 2.2 Replace incorrect `BEP_PD` and `ANS_NOMISMA_CC_BY_SA` labels and verify the misattribution check passes.

## 3. Review retained records

- [x] 3.1 Move high-risk classes to `data/corpus/quarantine/` and verify quarantined rows are absent from compiled output.
- [x] 3.2 Review records named in existing specs first, then the remaining quarantined varieties, cards, star runs and recent mintages, and verify each republished row has a citation.
- [x] 3.3 Sample-review the other retained datasets, store the results beside the checklists, and verify every published dataset has a passing result.

## 4. Tests

- [x] 4.1 Replace count assertions in the corpus test suites with checklist assertions and verify `scripts/security_and_coverage.sh` passes.
