## 1. Detection scoring

- [x] 1.1 Update rectangular candidate ranking in `backend/apps/catalog/image_processing.py` so `shape_hint` in (`rect`, `slab`) prefers outer/larger card-like aspects and demotes small landscape insets when a qualifying portrait outer candidate exists — verify by unit-calling detection on a synthetic dual-rect image and asserting the outer portrait wins
- [x] 1.2 Ensure `process_item_image` clean-cutout path for `rect`/`slab` uses the rescored winner and falls back to guarded GrabCut rather than accepting a rejected inset — verify with `process_item_image` assertions on dimensions/aspect

## 2. Regression coverage

- [x] 2.1 Add a synthetic fixture (portrait card + strong inner landscape text panel on a dark desk) via inline PIL or a checked-in fixture file — verify fixture loads in tests
- [x] 2.2 Assert `process_item_image(..., clean_cutout=True, shape_hint="rect")` yields a portrait result that retains the upper art band (not text-panel-only) — verify in `test_image_processing.py`
- [x] 2.3 Run backend image-processing pytest for touched modules and confirm coin/note paths still pass — verify with `pytest backend/tests/test_image_processing.py`

## 3. Verify & ship

- [x] 3.1 Run `openspec validate --change harden-trading-card-rect-cutouts --strict` with zero errors
- [x] 3.2 Open PR via `branch → commit → push → PR → merge` and deploy backend to HomeLab K3s `stackerstash` — verify pod rolls to new image
- [ ] 3.3 Manually re-scan a Pokémon-style card on iOS against production and confirm full-face cutout in vault — verify visually on device
