# Tasks

## 1. Coin-Show Privacy Blur (Frontend)

- [x] 1.1 Create `PrivacyBlurContext` persisted in `localStorage` and add header shield/eye toggle button
- [x] 1.2 Apply privacy masking to Dashboard totals, Collection cards/table, Container `location_notes`, and Item Detail financial/location fields; verify component tests

## 2. Public Showcase backend & redaction

- [x] 2.1 Add `PublicShowcase` and `ShowcaseInquiry` models with migrations and Free-tier (1 active showcase) quota check
- [x] 2.2 Implement authenticated CRUD `/api/v1/catalog/showcases/` and unauthenticated `GET /api/v1/public/showcases/{slug}` with strict allowlist serializer (`PublicShowcaseItemOut`), cert masking, and `location_notes` stripping
- [x] 2.3 Implement rate-limited `POST /api/v1/public/showcases/{slug}/inquire` email relay; verify pytest tests confirm zero PII/cost/location leakage

## 3. Public Showcase Frontend (`/s/:slug`)

- [x] 3.1 Build Showcase creation/redaction settings modal on Collection/Containers/Settings
- [x] 3.2 Build public `/s/:slug` gallery route with item lightbox, masked cert display, and optional inquiry modal
- [x] 3.3 Run backend pytest and frontend vitest/build checks
