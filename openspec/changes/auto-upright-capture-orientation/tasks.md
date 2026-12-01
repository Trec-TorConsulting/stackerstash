## 1. Orientation engine

- [x] 1.1 Extend or replace `auto_orient_upright` with `ensure_content_upright(img, shape_hint=...)` supporting `coin` (4-way legend/portrait scoring with confidence gate) plus existing rect/note behavior — verify unit tests rotate a synthetic sideways `ONE CENT` shield and an upside-down Lincoln bust to upright
- [x] 1.2 Invoke content-upright after cutout/auto-crop for `coin`, `rect`, `slab`, `note`, and applicable `None` paths in `process_item_image` (not only note/rect clean_cutout) — verify `process_item_image` integration tests for coin clean_cutout and card rect

## 2. Regression coverage

- [x] 2.1 Add fixtures for Obverse upside-down and Reverse 90°-rotated US cent cutouts; assert stored upright orientation independently — verify in `test_image_processing.py`
- [x] 2.2 Add a sideways trading-card fixture asserting top-edge-up after rect clean cutout — verify aspect + legend/header band position
- [x] 2.3 Assert low-confidence ambiguous images are left unrotated rather than randomly flipped — verify confidence-gate test

## 3. Verify & ship

- [x] 3.1 Run image-processing pytest + `openspec validate auto-upright-capture-orientation --strict` — verify both pass
- [ ] 3.2 PR via OpenSpec GitHub flow and deploy backend to K3s `stackerstash` — verify new pod
- [ ] 3.3 On iOS, capture a penny Reverse deliberately sideways and confirm vault image reads upright; confirm manual rotate still works — verify on device
