# Proposal

## Why

A clearly photographed **2019 Lincoln Shield Cent** was identified as a **2019 American Liberty High Relief Silver Medal** (SILVER, ~2.5 oz, ~$159 AI valuation). The identify cascade accepted an **`OCR_TEXT`** (text-only LLM) result—then cached it—after OCR saw only generic US legends (`LIBERTY`, `UNITED`, `PLURIBUS UNUM`, `2019`) without ever sending the image to Vision. The model hallucinated a bullion medal; appraisal compounded the error. Circulating coins that share motto text with medals/bullion are especially vulnerable.

## What Changes

- Require **grounding checks** before accepting or caching `OCR_TEXT` / text-only identify results (denomination/metal/category claims must be supported by OCR or static catalog—not invented).
- Escalate to **compact Vision AI** when OCR text is motto-rich but under-specified (e.g. year + LIBERTY without `CENT`/`ONE CENT`/diameter/metal cues), instead of short-circuiting on any titled OCR_TEXT response.
- Prefer deterministic local/static matches for common US circulating denominations when OCR contains strong cues (e.g. `ONE CENT` + year → Lincoln cent path) before text-only LLM.
- Do **not** persist ungrounded OCR_TEXT candidates into the image identification cache.
- Keep OCR_TEXT as a zero-image-token path for well-specified slabs, notes, and cards where OCR already contains the identifying fields.

## Capabilities

### New Capabilities

- (none)

### Modified Capabilities

- `vision-identification`: Tighten the local-first / OCR text-only tier so it cannot finalize or cache speculative bullion/medal IDs from generic mottos; require Vision escalation when text is under-grounded.

## Impact

- Backend: `backend/apps/vision/services.py` (`identify_images` step 3 short-circuit), OCR hint parsing / grounding helpers, image cache store gating, tests under `backend/tests/` for vision identify.
- Downstream: fewer bad `CollectionItem` titles and fewer text-only appraisals on wrong metal; existing bad cache entries for the penny hash may need invalidation or natural overwrite after fix.
- Deploy: HomeLab K3s backend after merge. No mobile API contract change.
