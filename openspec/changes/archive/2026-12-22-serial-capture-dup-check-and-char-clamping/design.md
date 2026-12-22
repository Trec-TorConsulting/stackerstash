# Design: Serial Capture, Duplicate Checks, and CharField Clamping

## Decisions
1. **Model-level CharField clamping in `CollectionItem.save()`**: Iterating `self._meta.concrete_fields` for `models.CharField` where `field.max_length` is set and `not field.choices` covers all endpoints (`create_item`, `update_item`, importers, hydration) in one place without altering enum fields or foreign keys.
2. **Workspace-scoped serial duplicate check (`_check_duplicate_serial_number`)**: Mirrors `_check_duplicate_cert_number` in `backend/apps/catalog/api.py`. Non-`CARD` items collide on `serial_number__iexact` across non-`CARD` categories; `CARD` items require both `serial_number__iexact` and `title__iexact` so two distinct cards numbered `15/99` do not collide.
3. **Live UI pre-check in `ScanAddPage.tsx`**: Debounced `api.getItems({ q: lookupTerm, limit: "10" })` check on `cert_number` / `serial_number` displays a non-blocking warning banner with a link to `/items/:id` prior to submission.
4. **Vision & OCR serial extraction**: Extended `backend/apps/vision/services.py` prompt rules to cover all categories and added labeled `SERIAL`/`S/N`/`SN` regex extraction in `backend/apps/vision/ocr.py` gated separately from `has_banknote_serial` so bars/coins are not misclassified as `PAPER`.
