# Tasks

## 1. Variety & Banknote OCR attribution

- [x] 1.1 Add structured variety/error fields (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`) and `pick_number`/`friedberg_number` to item/specs serializers and migrations
- [x] 1.2 Implement deterministic `classify_banknote_serial` utility and wire into Vision/OCR intake response; verify pytest unit tests for Star/Radar/Repeater/Solid/Binary/Ladder/Low

## 2. Grading Submission Batch backend

- [x] 2.1 Add `GradingSubmissionBatch` and `GradingSubmissionLine` models with migrations
- [x] 2.2 Implement `/api/v1/grading/batches/` CRUD, status transition endpoints, printable packing-list endpoint, and proportional fee roll-up service on `RETURNED`; verify pytest cost-basis roll-up tests

## 3. Frontend Submissions UI, Variety Lab & NFC

- [x] 3.1 Build **Submissions** page (batch creation, item picker, status pipeline, packing slip print, and return-grade completion modal)
- [x] 3.2 Add Variety Attribution section to `ItemDetailPage` and Fancy Serial badges to Banknote intake/detail
- [x] 3.3 Implement Web NFC (`NDEFReader` with feature detection) and Expo mobile NFC tap-to-verify handler for PCGS Gold Shield certs
- [x] 3.4 Run backend pytest and frontend vitest/build checks
