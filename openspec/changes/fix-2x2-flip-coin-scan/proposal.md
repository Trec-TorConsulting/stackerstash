# Proposal

## Why

A circulating cent in a cardboard 2x2 flip (a "flapper") is scanned as the holder instead of the coin. The live frame stays on the square cardboard, vault cropping keeps that square because the cent is only about 11% of the holder, mylar glare throws away a tight coin crop, and identification reads the flip as bullion packaging. A 1979 Lincoln Memorial cent then comes back as the wrong piece (often a flipper round or a 1979 Susan B. Anthony dollar) and the saved photo is not a usable picture of the cent.

## What Changes

- Frame and crop a circulating coin inside a near-square 2x2 to the coin rim on both the PWA and native scan cameras, including when the cent is much smaller than the cardboard and the window has a specular hotspot.
- Keep producing a coin-centered image for identification and for the vault photo. A glare warning may still ask for a retake; it must not drop the coin image or leave only the desk and the flip.
- Identify the piece as that circulating coin. A 1979 Lincoln cent is a copper Lincoln Memorial cent (about 19 mm, about 3.11 g), not a `FLIPPER` bullion lot and not a 1979 dollar, unless the mint mark and design actually show otherwise.
- Leave genuine bullion in a flip (handwritten weight and fineness, no circulating denomination) on the existing flipper path. Leave assay cards, proof sets, and card-shaped novelty coin-cards on the existing outer-rectangle path.
- Record that the coin was housed in a 2x2 so auto-sort can still file it under `Coins / Flip-2x2` after category stays `COIN`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `guided-camera-capture`: Live overlay and shape for a coin in a square 2x2 follow the coin, on PWA and native, and a mylar hotspot does not prevent a coin-centered still.
- `native-mobile-client`: Native corner brackets and subject overlay track the coin inside the flip, not the cardboard.
- `catalog-inventory`: Clean cutout and `auto_crop` of a circulating coin in a 2x2 isolate the coin even when its area is under a quarter of the holder and the cardboard has handwriting.
- `image-authenticity-and-quality-gate`: Specular glare on a flip window still yields a stored coin image and a non-blocking glare warning.
- `vision-identification`: A circulating US coin in a 2x2 is normalized to that coin, including a 1979 Lincoln Memorial cent, and invented precious-metal weight is cleared.
- `auto-sort-classification`: A circulating coin whose holder is a 2x2 sorts under `Coins / Flip-2x2` without requiring category `FLIPPER`.

## Impact

- Live detectors: `mobile/src/scan/assist/cameraMetrics.ts` and `frontend/src/lib/cameraMetrics.ts` (the web detector has no coin-inside-holder collapse). Client preview crop: `frontend/src/lib/autoCrop.ts`.
- Server crop and cutout: `backend/apps/catalog/image_processing.py` (`detect_subject_crop_box` holder-area rule, `_is_embedded_coin_in_card`, coin cutout) and shape hinting in `backend/apps/catalog/api.py`.
- Identify: `IDENTIFICATION_PROMPT` and `_normalize_candidate` in `backend/apps/vision/services.py`, OCR flip handling in `backend/apps/vision/ocr.py`, and static Lincoln Memorial enrichment already in the catalog.
- Sort: `backend/apps/catalog/auto_sort.py` (`_is_flip_2x2` today keys off category `FLIPPER` or the text `2x2`).
- Tests beside those modules. No API shape change beyond candidate fields already returned (category, title, year, denomination, series, metal, weight, notes, taxonomy path).
- Out of scope: production media redirects and CSP (`fix-production-edge-media-and-trust`), graded-slab dual split, and guessing a 1979-S proof Type 1 versus Type 2 when the mint mark is not legible.
