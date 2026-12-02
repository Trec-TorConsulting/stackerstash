# Change: Uplift Marketing Site, Specifications Accuracy, Accessibility, and SEO Edge Delivery

## Why
Audit Pods 5A and 5B (`pod5a_frontend_infra_seo_pwa.md`, `pod5b_frontend_marketing_specs.md`) identified high-impact product, accuracy, conversion, accessibility, and SEO gaps:
1. **Stale `ComingSoonPage` in Production (`P5B-SHRT-01`, `P5B-SHRT-02`):** `SiteFooter.tsx:49-51` links every page to `/coming-soon`, which displays `"In Active Development — Launching Soon"` and `"Built in Dev"` (`ComingSoonPage.tsx:55-59, 95`) with a one-off header linking to `/marketing`.
2. **Product & Technical Spec Inaccuracies (`P5B-MKT-01..04`, `P5B-SPEC-01..05`):**
   - `MarketingPage.tsx:525-528` and `marketingCatalog.ts:340-343` omit the shipped React Native / Expo iOS & Android app (`mobile/`).
   - `specificationsCatalog.ts:316-318` falsely claims `"Tesseract WASM"` on-device OCR instead of server-side `RapidOCR (ONNX Runtime)`.
   - `specificationsCatalog.ts:263-269` and `SpecificationsPage.tsx:592-594` render `1 Pound (Avoirdupois) & Troy Oz = 28.349523125 g` (confusing avoirdupois ounce `28.3495 g` with pound `453.59237 g`).
   - `SpecificationsPage.tsx:564, 725` renders `<MeltCalculatorCard />` without `spotPrices`, using hardcoded defaults while claiming `"Live"` spot markets, and renders both calculators twice in the `"All Specifications"` tab (`lines 461-463, 563-564, 723-729`).
   - `marketingCatalog.ts:57-60, 212` reports `11` grading services vs `13` in `specificationsCatalog.ts`, and omits `1/4`, `1/2`, `2` Goldbacks.
3. **Conversion & Growth Gaps (`P5B-MKT-05`, `P5B-MKT-06`, `P5B-UX-01`):** Pricing CTAs route to `/register` without `?plan=` context (`MarketingPage.tsx:318-323`), there is no Dedicated Server inquiry flow, no interactive demo / social proof / newsletter capture, and `PublicHeader.tsx:34-54` share feedback never resets.
4. **WCAG 2.1 AA & SEO/Edge Delivery Gaps (`P5A-A11Y-01`, `P5B-A11Y-01`, `P5A-SEO-01..04`, `P5A-SEC-01`):** `index.html:5` disables pinch-to-zoom (`user-scalable=no`); `MeltCalculatorCard`, `SpecificationsPage`, and `SiteFooter` have orphaned labels, missing `tablist`/`aria-pressed` semantics, and `text-slate-500`/`600` contrast failures; `seo.ts:289` and `prerender.mjs:27-28` have `</script>` and `$` replacement hazards; `App.tsx:135` soft-404s unknown routes to `/login`; `prerender.tsx` ignores `VITE_SITE_MODE` and `main.tsx` uses `createRoot`; and `nginx-security-headers.conf` omits HSTS, COOP, CORP, and `style-src-attr`.

## What Changes
- **MODIFIED (`public-marketing-website`):**
  - Replace the stale `/coming-soon` footer link and `ComingSoonPage` copy with a `PublicHeader`-based Roadmap/Changelog (or redirect), showcase native iOS/Android apps alongside the Web PWA, add social proof / interactive demo / newsletter capture, and pass `?plan=` on `/register` CTAs (plus Dedicated Server inquiry).
  - Fix Copper mass conversion (`453.59237 g` / `28.349523125 g`), replace `Tesseract WASM` with `RapidOCR (ONNX Runtime)`, wire live public spot quotes (or clear benchmark badge) to `MeltCalculatorCard`, deduplicate calculators on `"All Specifications"`, sync `13` grading services and `1/4`/`1/2`/`2` Goldbacks, and fix `PublicHeader` share feedback, `rel="noopener noreferrer"`, and WCAG 2.1 AA contrast/ARIA.
- **MODIFIED (`seo-social-and-edge-delivery`):**
  - Remove `maximum-scale=1.0, user-scalable=no` from `frontend/index.html:5`, escape `</script>` in JSON-LD (`seo.ts:289`), use function replacers in `prerender.mjs:27-28`, respect `VITE_SITE_MODE` + `hydrateRoot`, add a `noindex` `NotFoundPage`, remove dead `/specs` prerender, add `<lastmod>` in `sitemap.xml`, and add HSTS/COOP/CORP/`style-src-attr` in `nginx-security-headers.conf`.

## Impact
- Affected capabilities: `public-marketing-website`, `seo-social-and-edge-delivery`
- Affected files: `frontend/index.html`, `frontend/nginx-security-headers.conf`, `frontend/public/sitemap.xml`, `frontend/public/robots.txt`, `frontend/scripts/prerender.mjs`, `frontend/src/main.tsx`, `frontend/src/prerender.tsx`, `frontend/src/App.tsx`, `frontend/src/lib/seo.ts`, `frontend/src/data/marketingCatalog.ts`, `frontend/src/data/specificationsCatalog.ts`, `frontend/src/pages/MarketingPage.tsx`, `frontend/src/pages/ComingSoonPage.tsx`, `frontend/src/pages/SpecificationsPage.tsx`, `frontend/src/components/PublicHeader.tsx`, `frontend/src/components/SiteFooter.tsx`, `frontend/src/components/specifications/*`
