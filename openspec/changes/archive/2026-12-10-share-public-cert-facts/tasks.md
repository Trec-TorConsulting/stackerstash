# Tasks

## 1. Shared identity table

- [x] 1.1 Add a public cert identity table keyed by grading service and cert number, with a 30-day TTL and only grade, designation, year, denomination, title, mint mark, and catalog number. Verify a migration test and a test that a PCGS fixture write stores no `market_value`, raw JSON, or workspace id.
- [x] 1.2 Keep price, raw provider bodies, and Numista query rows on the existing per-vault cache. Verify a test that vault B cannot read vault A's price or Numista row, and that vault B can read grade and title for the same cert number.

## 2. Read path

- [x] 2.1 Merge shared identity under the vault price row for identification and appraisal. A vault without a token gets identity only. Do not write a shared row for errors or verification-URL-only results. Verify an identify test for a second workspace with no PCGS token, and a test that a URL-only lookup creates no shared row.

## Workflow follow-up

- Do not backfill old vault cache rows. The next successful lookup fills the shared table.
