# Design: Uplift Marketing Site, Specifications Accuracy, Accessibility, and SEO Edge Delivery

## Architectural Decisions

### 1. Marketing Uplift, Roadmap & Plan-Aware Funnels (`P5B-SHRT-01..02`, `P5B-MKT-01, 05, 06`)
- **ComingSoonPage Retirement/Repurpose:** Update `SiteFooter.tsx:49-51` to link to `/roadmap` (or `/specifications` / changelog) instead of a `"Launching Soon"` page, and update `ComingSoonPage.tsx` to use `<PublicHeader />` with current shipped milestones rather than `"Built in Dev"` and internal `/marketing` links.
- **Native Mobile Showcase:** Update `MarketingPage.tsx`, `marketingCatalog.ts`, and `SiteFooter.tsx` to feature the React Native / Expo iOS and Android apps alongside the installable Web PWA.
- **Conversion Funnel:** Update pricing tier CTAs (`MarketingPage.tsx:318-323`) to link to `/register?plan=${tier.id}` (with `AuthPage` pre-selecting the plan) and route `Dedicated Server` (`$99.99/mo`) to a dedicated inquiry action. Add an interactive read-only demo link, collector testimonials/community proof, and a footer changelog/newsletter signup.

### 2. Technical Specifications & Calculator Accuracy (`P5B-MKT-02..04`, `P5B-SPEC-01..05`)
- **OCR Claim:** Update `VISION_PIPELINE_SPECS` (`specificationsCatalog.ts:316-318`) from `Tesseract WASM` to `RapidOCR (ONNX Runtime) + Deterministic Regex` executed server-side.
- **Copper Mass & Formatting:** Fix `specificationsCatalog.ts:263-269` so Copper's `unit` and `conversionToGrams` are mathematically consistent (`Avoirdupois Pound` = `453.59237 g`, noting `1 lb = 14.583333 oz t` and `1 oz avdp = 28.349523125 g`). Format sub-dollar spot rates (`< 10`) in `MeltCalculatorCard.tsx` with 3 decimal places (`$0.288/oz t`), support `lb` unit selection, and sync `initialMetal` via `useEffect`.
- **Live Spot Wiring & Deduplication:** Fetch public spot quotes on `SpecificationsPage.tsx` (or display an explicit `"Benchmark Reference Rate"` badge when `spotPrices` is absent) and render `MeltCalculatorCard` and `GradingRoiCard` once per view (not duplicated in `"All Specifications"`). Add a `"Custom Fee"` mode to `GradingRoiCard.tsx`.
- **Catalog Parity:** Derive `GRADING_SERVICES` count (`13`) from `GRADING_SERVICES_CATALOG` and include `1/4`, `1/2`, and `2` Goldbacks in `GOLDBACK_AURUM_DENOMINATIONS`.

### 3. Accessibility & Edge/SEO Hardening (`P5A-A11Y-01`, `P5B-A11Y-01`, `P5A-SEO-01..04`, `P5A-SEC-01`)
- **WCAG 2.1 AA:** Remove `maximum-scale=1.0, user-scalable=no` from `frontend/index.html:5`. Replace orphaned `<label htmlFor={unitSelectId}>` in `MeltCalculatorCard.tsx:197-223` with `<span id={unitSelectId}>` + `role="group"` + `aria-pressed`; add `role="tablist"`/`role="tab"`/`aria-selected` in `SpecificationsPage.tsx:162-187`; wire `aria-controls`/`aria-labelledby` on accordions/tabpanels; upgrade `text-slate-500`/`text-slate-600` to `>= text-slate-400` on dark backgrounds; reset `PublicHeader` share feedback after 2500ms; use `rel="noopener noreferrer"`.
- **SEO & Prerendering:** Escape `<` as `\u003c` in `seo.ts:289` JSON-LD; use replacer functions `() => ...` in `prerender.mjs:27-28`; honor `VITE_SITE_MODE` in `prerender.tsx` and use `hydrateRoot` in `main.tsx` when `#root` has prerendered markup; add a `noindex, nofollow` `NotFoundPage` for `path="*"`; remove `"/specs"` from `PRERENDER_ROUTES`; add `<lastmod>` to `sitemap.xml` and `Disallow: /login` / `/register` in `robots.txt`.
- **Nginx Security Headers:** Add `Strict-Transport-Security`, `Cross-Origin-Opener-Policy: same-origin`, `Cross-Origin-Resource-Policy: same-origin` (with `cross-origin` override on `/og-image.png`), `X-Permitted-Cross-Domain-Policies: none`, and `style-src 'self'; style-src-attr 'unsafe-inline'` in `frontend/nginx-security-headers.conf`.
