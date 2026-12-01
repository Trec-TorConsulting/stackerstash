# Design: Grading Submissions, Variety Lab & NFC Tap Read

## Context

`numismatic-specs-enrichment` currently stores a single free-text `variety` and `catalog_numbers` JSON, and `banknote-specs-and-catalog` already defines fancy serial classifications for display. This change formalizes structured attribution fields, connects OCR serial extraction to fancy-serial tagging, and closes the loop after `raw-item-grade-estimation` by tracking physical grading submissions.

## Goals / Non-Goals

- **Goals:**
  - Track batch-level shipping/insurance/handling costs and allocate them proportionally (by declared value or equally per item) into each returned item's cost basis.
  - Transition items cleanly from raw to `SLAB` upon `RETURNED` completion without losing original photos or cost history.
  - Detect PCGS Gold Shield NFC tags (`https://www.pcgs.com/cert/...`) via Web NFC (`NDEFReader` where supported, with graceful unsupported-browser fallback) and Expo NFC on mobile.
  - Run deterministic regex/pattern classification on OCR-extracted banknote serials (no extra LLM call needed).
- **Non-Goals:**
  - Direct API submission into PCGS/NGC portals (carriers do not expose public submission-creation APIs; printable packing slips + manual/status updates are the universal workflow).

## Decisions

- **Submission Batch & Line Schema:** `GradingSubmissionBatch(vault, service, submission_number, tier_name, status, shipped_date, expected_return_date, shipping_fee, insurance_fee, handling_fee, notes)` and `GradingSubmissionLine(batch, item, declared_value, grading_fee, variety_fee, crossover_fee, returned_grade, returned_cert_number, status)`.
- **Fee Roll-Up Formula:** On batch/line completion (`RETURNED`), `allocated_batch_fee = (batch.shipping_fee + batch.insurance_fee + batch.handling_fee) * (line.declared_value / total_declared_value)` (or equal split if declared values are 0). Total line cost addition `= line.grading_fee + line.variety_fee + line.crossover_fee + allocated_batch_fee` is added to `item.purchase_price` (and recorded in `specs_provenance.grading_fees_rolled_up`).
- **Fancy Serial Classifier:** Pure Python function `classify_banknote_serial(serial: str) -> list[str]` checking trailing `★`/`*` (`STAR_NOTE`), palindrome (`RADAR`), `ABCDABCD` (`REPEATER`), all same digit (`SOLID`), 2 unique digits (`BINARY`), ascending/descending sequence (`LADDER`), and numeric `< 1000` (`LOW_SERIAL`).
- **NFC Handling:** Parse `pcgs.com/cert/<cert_number>` from NDEF URI records; trigger existing cert lookup / item search.

## Risks / Trade-offs

- **Web NFC Browser Support:** `NDEFReader` is supported on Chrome for Android but not iOS Safari. Mitigated by feature-detecting `'NDEFReader' in window`, hiding or labeling the Web NFC button appropriately on iOS Safari, and supporting native NFC in the Expo mobile client.
