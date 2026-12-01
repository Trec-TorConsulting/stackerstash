## 1. Grounding gate

- [x] 1.1 Implement `_ocr_text_candidate_is_grounded(ocr_text, hints, candidate)` (or equivalent) in vision services/OCR helpers covering metal/bullion reject, coin denomination alignment, slab cert allow, card allow — verify with unit tests for motto-only silver medal reject and ONE CENT / slab allow cases
- [x] 1.2 In `identify_images` step 3, only return/cache `OCR_TEXT` when grounding passes; on failure continue to compact Vision escalation — verify integration test that motto-only OCR does not short-circuit before Vision mock is called

## 2. Cache and local hints

- [x] 2.1 Skip `store_image_cache` for ungrounded OCR_TEXT; on CACHE lookup, reject OCR_TEXT-sourced hits that fail grounding so poisoned entries self-heal — verify cache hit of bad medal candidate is ignored and cascade continues
- [x] 2.2 When OCR contains strong `ONE CENT`/cent cues + year, ensure hints/static path prefer circulating cent over bullion before text-only LLM — verify unit/hint parse test

## 3. Verify & ship

- [x] 3.1 Run vision/OCR pytest coverage for new branches and `openspec validate fix-ocr-text-overconfident-misid --strict` — verify both pass
- [x] 3.2 Open PR (`branch → push → PR → merge`) and deploy backend to HomeLab K3s `stackerstash` — verify new pod image
- [x] 3.3 Re-identify or rescan the 2019 Lincoln Shield Cent on device and confirm title/metal are cent/copper-plated—not American Liberty silver medal — verify in vault UI
