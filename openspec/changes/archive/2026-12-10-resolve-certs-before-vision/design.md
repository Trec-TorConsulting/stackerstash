# Design

## Context

See proposal.md. `identify_images` already calls `lookup_cert_cache` for a title and grade hint, then continues into OCR text LLM and Vision AI. `lookup_cert_metadata` in appraisal calls PCGS or PSA when a token exists, and otherwise returns a verification URL. PCGS responses include `PriceGuideValue` plus coin facts. The identify budget is 35 seconds, and OCR is skipped under 10 seconds.

## Goals / Non-Goals

**Goals:**

- Use a live cert lookup as its own identify tier when a cert number is already in hand.
- Return `CERT_LOOKUP` only when identity facts are sufficient.

**Non-Goals:**

- A global cert cache (`share-public-cert-facts`).
- New grading-service clients or HTML scraping.
- Skipping local authenticity checks.

## Decisions

1. **Where it sits.** After barcode, OCR, and the static catalog miss, and before `_attempt_ocr_fallback` and Vision AI. A static catalog hit still returns immediately and does not wait on PCGS. Alternative: call PCGS before OCR. Rejected because the cert number often comes from OCR.
2. **Sufficient facts.** Require `grade` plus one of title, year, denomination, or catalog number. Map PCGS `Year`, `Denomination`, `Name`/`Title`, `MintMark`, and `PCGSNo` into the candidate in addition to the fields already copied into specs. Price is stored in the existing vault cert cache for appraisal and is not required to skip Vision AI.
3. **Insufficient facts.** Keep service, cert number, and verification URL on the candidate and continue. NGC, PMG, CACG, and the rest without a token follow this path. No new HTTP host.
4. **Deadline.** If fewer than 10 seconds remain, skip the live call. Use the same cert validation and URL encoding as appraisal. A provider timeout is a miss, not a 500.
5. **Provider label.** `provider_used=CERT_LOOKUP`. Do not label it `CACHE` when this request performed the HTTP call. A pure cache read may still return through the existing cache path earlier in the function.
6. **Authenticity.** Call `_run_image_verification` before returning, as the other success paths do.

## Risks / Trade-offs

- [PCGS coin name disagrees with the photo] → The grading service fact is the slab identity. Vision AI is skipped only when the grade and a second fact are present. The collector still reviews before save.
- [Lookup eats the identify budget] → The 10-second reserve matches the OCR reserve. Timeout is bounded by the existing cert client timeout.
- [Price from this call is vault-scoped] → Writes stay on `store_cert_cache` for the active workspace. Shared identity is a different change.

## Migration Plan

Backend only. No migration. Rollback removes the tier; identify returns to OCR-then-vision.

## Open Questions

None.
