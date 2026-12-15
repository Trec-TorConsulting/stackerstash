# Tasks

## 1. Dual-extract guards

- [x] 1.1 Add a holder-porthole guard in `extract_coin_and_slab_images` that rejects circular coin candidates whose disk engulfs holder label/body when a rectangular holder silhouette exists, and verify with a unit test that a large circle over a synthetic tall slab is not returned as the coin layer
- [x] 1.2 Relax companion keep rules so a plausible holder (`slab_clean` or `slab_tall` with area/aspect sanity) is retained as the slab layer even when full `slab_ok` fails, and verify existing `test_extract_coin_and_slab_images_returns_both_layers` still passes plus a new partial-isolation case keeps `slab_res`
- [x] 1.3 Add regression synthetics for inverted-label and landscape label-beside-coin geometries; verify coin face (if any) is window-sized and companion height > width with non-circular holder alpha

## 2. Upload fallback

- [x] 2.1 In graded dual-split upload, when dual returns an unsafe coin-only result or `(None, None)`, fall through to `process_item_image` with `shape_hint="slab"` instead of saving a holder porthole; verify with an API test that a PCGS `SLAB` Obverse upload yields `SLAB_FRONT` (or rectangular `OBVERSE`) and not a circular-masked holder-only face
- [x] 2.2 Confirm PMG / card-grader paths still skip dual split (existing catalog tests stay green)

## 3. Integration check

- [x] 3.1 Run the focused image-processing and catalog dual-split tests (`pytest` targeting the new and existing dual-extract cases) and verify all pass
