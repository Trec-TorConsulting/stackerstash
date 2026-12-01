# Tasks: Uplift Marketing Site, Specifications Accuracy, Accessibility, and SEO Edge Delivery

## 1. Marketing Site & Roadmap Uplift
- [ ] 1.1 Replace the `/coming-soon` footer link in `SiteFooter.tsx:49-51` and update `ComingSoonPage.tsx` to use `<PublicHeader />` with current roadmap/changelog status instead of `"Launching Soon"` / `"Built in Dev"` and internal `/marketing` links.
- [ ] 1.2 Add native iOS/Android mobile app (`mobile/`) positioning across `MarketingPage.tsx`, `marketingCatalog.ts`, and `SiteFooter.tsx`.
- [ ] 1.3 Wire pricing tier CTAs in `MarketingPage.tsx:318-323` to `/register?plan=${tier.id}` (and Dedicated Server inquiry), and add interactive demo, social proof, and newsletter/changelog capture.
- [ ] 1.4 Fix `PublicHeader.tsx:34-54` share feedback timer reset and clipboard error handling, and standardize `rel="noopener noreferrer"` on external links.

## 2. Specifications & Calculators Accuracy + WCAG 2.1 AA
- [ ] 2.1 Fix Copper mass conversion in `specificationsCatalog.ts:263-269` (`453.59237 g` / `lb` vs `28.349523125 g` / `oz avdp`), update `MeltCalculatorCard.tsx` to format sub-dollar rates to 3 decimals, support `lb`, and sync `initialMetal`.
- [ ] 2.2 Replace `Tesseract WASM` in `specificationsCatalog.ts:316-318` with `RapidOCR (ONNX Runtime) + Deterministic Regex`, sync `13` grading services in `marketingCatalog.ts`, and add `1/4`, `1/2`, `2` Goldbacks.
- [ ] 2.3 Wire public live spot quotes (or a clear benchmark badge) to `MeltCalculatorCard` on `SpecificationsPage.tsx`, eliminate duplicate calculator rendering on the `"All Specifications"` tab, and add a custom fee option to `GradingRoiCard.tsx`.
- [ ] 2.4 Fix WCAG 2.1 AA issues: remove `user-scalable=no` (`index.html:5`), fix `MeltCalculatorCard` `role="group"`/`aria-pressed`, add `tablist`/`tab`/`aria-selected` (`SpecificationsPage.tsx`), wire `aria-controls`, and upgrade `text-slate-500`/`600` to `>= text-slate-400`.

## 3. SEO, Prerendering & Edge Security Headers
- [ ] 3.1 Escape `<` in `seo.ts:289` JSON-LD, use function replacers in `prerender.mjs:27-28`, honor `VITE_SITE_MODE` in `prerender.tsx`, and use `hydrateRoot` in `main.tsx` for prerendered pages.
- [ ] 3.2 Add a `noindex, nofollow` `NotFoundPage` for `path="*"` in `App.tsx`, remove dead `"/specs"` from `PRERENDER_ROUTES`, add `<lastmod>` to `sitemap.xml`, and disallow `/login`/`/register` in `robots.txt`.
- [ ] 3.3 Harden `frontend/nginx-security-headers.conf` with `Strict-Transport-Security`, `Cross-Origin-Opener-Policy`, `Cross-Origin-Resource-Policy`, `X-Permitted-Cross-Domain-Policies`, and `style-src 'self'; style-src-attr 'unsafe-inline'`.

## 4. Verification
- [ ] 4.1 Update `frontend/src/__tests__/marketingSeo.test.tsx` to assert Copper/OCR spec accuracy, HSTS/COOP/CORP/CSP headers, JSON-LD `</script>` escaping, `sitemap.xml` parity, and accessibility attributes.
- [ ] 4.2 Run `npm test` and `npm run build` in `frontend/` and verify 100% test pass and clean prerender output.
