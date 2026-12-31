# Design

## Context

See [proposal.md](./proposal.md) for motivation. The current intake pipeline runs RapidOCR on `1280px`-downscaled images, skips the top-45% slab-label crop when a year is already found, lacks adaptive contrast for stamped metallic surfaces, drops several parsed fields in `_merge_ocr_hints_into_parsed()` and `ScanAddPage.tsx`, and has no general taxonomy or detection for secondary slab stickers beyond a `cac_sticker` model field.

## Goals / Non-Goals

**Goals:**
- Maximize deterministic, zero-token metadata extraction from local OCR (`RapidOCR` + iOS Vision + Browser `TextDetector`) across slabs, banknotes, stamped bullion bars, COAs, and trading cards.
- Route 100% of extracted fields (including grade/surface modifiers, varieties, errors, mintage, and slab stickers) through merge, grounding, UI review, and comp-search queries.
- Detect and explain all major secondary slab stickers (`CAC`, `CMQ`, `CMQ-X`, `Eagle Eye Photo Seal`, `QA Check`, `MAC`, `MBA`, `PWCC / Fanatics Collect Eye Appeal`, `Fanatics Authentic`, `Goldin`) with structured market-value impact.

**Non-Goals:**
- Replacing Vision AI for physical surface grading or defect inspection on **raw** (unlabeled) coins, bills, or cards—OCR only extracts printed/stamped/handwritten text and holder labels.
- Bypassing third-party grader rate limits or anti-bot protections during cert verification.

## Decisions

1. **Multi-Pass ROI + CLAHE Preprocessing within Bounded OCR Budget (`backend/apps/vision/ocr.py`)**
   - *Decision*: Run a fast `1280px` full-frame pass first; then trigger targeted high-resolution (`1600px–2048px`) ROI passes based on what cues appear:
     - **Slab cues** (`PCGS`, `NGC`, `PMG`, `ANACS`, `ICG`, `CACG`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`): always run top-45% label crop so fine designations, mint marks, `Details` reasons, and `VAM`/`FS` varieties are read cleanly.
     - **Bullion / stamped-metal cues** (`GEIGER`, `EDELMETALLE`, `ASSAY`, `PAMP`, `VALCAMBI`, `.999`, `FINE SILVER`): apply `cv2.bilateralFilter` + `cv2.createCLAHE(clipLimit=3.0, tileGridSize=(8,8))` on all faces (especially back-of-bar) to lift indented metallic serials without amplifying glare.
     - **COA / Banknote / Card cues**: run sharpened high-res pass on bottom/corner regions for card numbers (`SWSH039`, `142/500`), banknote `Fr.`/`Pick#`/serials, and COA mintage/edition blocks.
   - *Alternative considered*: Running full `2048px` CLAHE on every image unconditionally. Rejected because it would exceed the 2.5s–4.5s OCR budget on multi-photo uploads.

2. **Unified `slab_stickers` JSONField + Backward-Compatible `cac_sticker` (`backend/apps/catalog/`)**
   - *Decision*: Keep `Item.cac_sticker` (`NONE`/`GREEN`/`GOLD`) for backward compatibility with existing filters/indexes, and add `Item.slab_stickers` (`JSONField`, default `list`) storing `[{"service": "CMQ", "tier": "CMQ_X", "source": "OCR|CV|USER", "confidence": 0.9, "market_impact": "HIGH"}]`, backed by a static reference dataset `slab_stickers.json`.
   - *Detection*: Combine OCR text matching (`CAC`, `CMQ`, `CMQ-X`, `EAGLE EYE`, `RICK SNOW`, `QA CHECK`, `MAC`, `MBA`, `PWCC`, `FANATICS`) with an optional OpenCV HSV color + oval/diamond contour check on slab fronts for CAC Green/Gold beans and QA/MBA stickers when text on the tiny sticker is unreadable.
   - *Alternative considered*: Adding separate columns per sticker service. Rejected because new sticker services emerge over time and collectors often stack multiple stickers (e.g., CAC + Eagle Eye Photo Seal on an Indian Head Cent).

3. **Non-Destructive Merge & Comp Query Enrichment (`services.py`, `identify_merge.py`, `ScanAddPage.tsx`)**
   - *Decision*: Expand `_merge_ocr_hints_into_parsed()` and `MERGE_FIELDS` to carry `mint_mark`, `strike_designation`, `color_designation`, `is_details_grade`, `details_reason`, `surface_problems`, `variety`, `error_type`, `mintage`, `friedberg_number`, `pick_number`, `card_number`, `set_code`, `cac_sticker`, and `slab_stickers`. OCR/label values fill empty fields or override ungrounded guesses, but never overwrite `USER`-locked edits.
   - *Comps*: Append active high-impact sticker tokens (`CAC`, `CAC Gold`, `CMQ`, `Eagle Eye`, `QA`, `MBA`) and `Details`/error/variety qualifiers to marketplace comp search queries so appraisals price stickered and problem coins accurately.

## Risks / Trade-offs

- **False-positive sticker color detection on toned coins or green/gold slab backgrounds** -> Mitigation: Restrict CV color-contour checks to the slab frame/border outside the central coin circle, require plausible sticker aspect ratio/area, and mark CV-only detections with lower confidence (`<= 0.70`) so users can confirm in the review form.
- **OCR latency on 4-photo uploads** -> Mitigation: Gate secondary ROI/CLAHE passes behind the existing `ocr_deadline` monotonic budget (`2.5s–4.5s`) and skip redundant passes once high-confidence structured fields are already populated.
- **Mintage confusion on numbered editions (`142/500` vs card `142/198`)** -> Mitigation: Only treat `X/Y` as `serial_number` + `mintage = Y` when COA/edition/limited-edition context or non-TCG cues are present; in trading-card context without `serial`/`limited`/`COA`, route `X/Y` to `card_number`.
