# Tasks

## 1. Live framing of a coin inside a 2x2

- [x] 1.1 In `mobile/src/scan/assist/cameraMetrics.ts`, treat a round rim centered in a near-square holder as the coin, including when the cent is close in brightness to the cardboard. Keep card-aspect outers as cards. Verify `mobile/src/scan/__tests__/assist/liveFrameAnalysis.test.ts`: the existing dark-disk case still passes, and a new case with a cent only slightly darker than a bright square classifies as `coin` with the overlay on the disk rather than the cardboard.
- [x] 1.2 Apply that same rim rule in `frontend/src/lib/cameraMetrics.ts`, which today has no inner-holder collapse. Verify `frontend/src/__tests__/cameraMetrics.test.ts` with a square-flip fixture and a trading-card fixture that still stays a card.

## 2. Preview crop sent to identify

- [x] 2.1 In `frontend/src/lib/autoCrop.ts`, when the foreground box is a near-square flip and a coin rim sits inside it, set the preview crop to the coin (full rim, not the cardboard). Leave wide cards and assay-like rectangles on the outer box. Verify `frontend/src/__tests__/autoCrop.test.ts` with a cent-in-flip fixture and an existing card fixture that does not shrink to a printed coin.

## 3. Server crop, cutout, and glare

- [x] 3.1 In `backend/apps/catalog/image_processing.py`, prefer a centered circle inside a near-square holder even when the circle is under a quarter of the holder, for both automatic crop and clean cutout. Do not treat a tan, handwritten flip surround as an embedded coin in a card. Keep the holder-wins rule for wide rectangles. Verify `backend/tests/test_image_processing.py`: `test_cutout_matrix_flip_2x2_coin_primary` still passes, a new cent-smaller-than-holder case stores a square coin image whose interior is the cent, and an assay or wide-card case still keeps the rectangle.
- [x] 3.2 When a coin rim is found, do not drop that crop because a specular hotspot sits on the window. When no rim is found, keep the uploaded frame and surface the existing non-blocking glare or "coin not isolated" warning, and do not write an empty image. Verify a processing test for a hotspot-on-window fixture and a no-rim fixture in `backend/tests/test_image_processing.py` or the quality-gate tests that already cover glare warnings.

## 4. Identification of a circulating coin in a flip

- [x] 4.1 Narrow the flip rule in `IDENTIFICATION_PROMPT` so handwritten fineness and weight apply only when there is no circulating denomination. In `_normalize_candidate`, a cent, Lincoln, or Memorial face clears gold and silver metal, fineness, and troy weight; `metal_type` stays `NONE`. Year 1979 plus that face becomes a Lincoln Memorial cent and does not become a Susan B. Anthony dollar. An illegible mint mark does not become an S proof or a Type 1 versus Type 2 variety. Notes record a 2x2 holder without replacing the title. A bullion round in a flip with fineness and no circulating denomination keeps its weight. Verify `backend/tests/test_identify_candidate_guards.py` for those four cases.
- [x] 4.2 After that normalization, fill gross grams, diameter, and copper-alloy composition from the existing static Lincoln Memorial cent record (1959–1982) when the match is that type. Do not set `metal_type` to `COPPER`. Leave 1982 unresolved between copper and zinc unless the match says which. Verify a unit test that a 1979 cent candidate receives memorial specs and `metal_type` `NONE`.

## 5. Taxonomy for a coin that stays COIN

- [x] 5.1 Confirm save copies the holder note onto the item, and that `_is_flip_2x2` places a `COIN` whose notes contain `2x2` under `Coins / Flip-2x2`. A Lincoln cent with no 2x2 note keeps its country path. Verify an auto-sort unit test for both cases.

## 6. Cross-path check

- [x] 6.1 Run the touched mobile, frontend, and backend tests together (the files named above) and confirm they pass, including the new cent-in-flip cases for overlay, preview crop, stored image, and the 1979 Lincoln candidate.

## Workflow follow-up

- Archive this change after implementation review.
