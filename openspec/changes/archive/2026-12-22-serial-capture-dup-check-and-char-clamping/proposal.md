# Proposal: Serial Number Capture, Duplicate Checks, and CharField Clamping

## Why
1. Adding a paper dollar bill from Scan & Add returned HTTP 500 (`django.db.utils.DataError: value too long for type character varying(32)`) when AI-extracted or hydrated fields (such as `friedberg_number`, `estimated_grade`, or `year`) exceeded 32 characters.
2. Vision identification and local OCR focused on banknote/bar serials and missed labeled serial numbers on other item types (coins, rounds, medals, CoA/assay cards).
3. Duplicate checks existed for slab `cert_number`, but not for `serial_number` on paper currency, bars, coins, or numbered cards, nor did Scan & Add warn users before submission.

## What Changes
- **CollectionItem CharField Clamping**: Clamp non-choice `CharField` values to `field.max_length` in `CollectionItem.save()` so oversized strings never raise database truncation 500 errors.
- **Universal Serial Number Capture**: Expand the Vision prompt and local OCR (`SERIAL` / `S/N` / `SN` patterns) to capture visible serial numbers across paper currency, bars, coins, rounds, medals, CoA/assay cards, trading cards, and slabs.
- **Duplicate Serial Number Checks**: Enforce workspace-scoped duplicate `serial_number` checks in `create_item` and `update_item` (409 Conflict; scoped by `title` for `CARD` so different cards with the same numbered parallel remain allowed) and add a live debounced duplicate warning banner in `ScanAddPage`.
