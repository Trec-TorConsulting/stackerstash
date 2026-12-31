# Design: Cert Lookup & Vault Crop/Data Hygiene

## 1. Mobile Cert Lookup Flow (`ScanReviewScreen.tsx`)
- In `runSmartIdentification`, the offline precheck currently short-circuits whenever `pre.matched && pre.candidate && askBeforeByok`.
- Change this guard to `if (pre.matched && pre.candidate && askBeforeByok && !effectiveBarcodeHint)`: when a `cert_number` is present, proceed to `api.identifyImages(..., { allowAiEscalation: false, barcodeHint: effectiveBarcodeHint, ocrTextHint: onDeviceText })` so the backend runs `CERT_LOOKUP` (0 AI tokens) and `STATIC_CATALOG` without triggering paid AI escalation.

## 2. Backend Slab Cropper & Upright Orientation (`image_processing.py`)
- Investigate why `extract_coin_and_slab_images` returned `slab=None` on `c8ca6596_REVERSE.png` (even though `_detect_slab_rails_bounds` found `(416, 860, 990, 1543)`) and why `_detect_slab_rails_bounds` returned `None` on `94afa874_OBVERSE.png` / `94afa874_REVERSE.png`.
- Add a centered-ROI fallback for `_detect_slab_rails_bounds` (cropping out peripheral desk edges/keyboards in the outer 15% when the full-frame pass returns `None`) and ensure `extract_coin_and_slab_images` falls back to `_detect_slab_rails_bounds` + `auto_orient_upright` when the transparent cutout check rejects a valid rectangular holder.

## 3. Idempotent Vault Repair (`repair_vault_hygiene.py`)
- Dry-run by default (`--apply` to commit changes).
- **Photo repair**: For any `SLAB` `ItemPhoto` whose dimensions indicate an uncropped phone frame (`max(w, h) >= 1400` or `w > h` landscape for a portrait slab) or `180°` upside-down orientation, run the improved slab cropper + `auto_orient_upright` (saving original bytes to `original_image` if not already set, and regenerating thumbnail/variants).
- **Metadata repair**:
  - Strip `.grade` suffix from PCGS `cert_number` (e.g. `855030.69` → `855030`).
  - Correct known US coin metal/fine-weight/denomination errors (e.g. clad Jefferson nickels 1946+ non-silver, clad quarters/dimes/halves/dollars 1965+ non-silver unless explicitly Silver Proof/40% Ike/Bicentennial, 1946–1964 dimes 90% silver `0.07234 oz`, ASE `1.000 oz` / `0.999 oz`, Morgan Dollar `0.77344 oz`, Indian Head Cent bronze/copper-nickel).
  - Run `lookup_cert_metadata` where tokens/cache exist to enrich `cert_verification_status`, `mint_mark`, `grade`, and `title`.
