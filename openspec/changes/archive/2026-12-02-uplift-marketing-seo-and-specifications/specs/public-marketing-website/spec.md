# public-marketing-website Specification

## MODIFIED Requirements

### Requirement: Complete platform offering and feature matrix
The system SHALL showcase the native iOS and Android mobile apps alongside the installable Web PWA, provide social proof, an interactive demo, and newsletter capture, and retire stale `"Launching Soon"` / `"Built in Dev"` copy.

#### Scenario: Visitor reviews AI intake, capture, and sorting offerings
- **WHEN** a visitor reads the feature sections on `/` or `/features`
- **THEN** guided camera capture (Circle/Rect/3:4 Card reticles, 1x–3x zoom, auto-crop and tilt deskew, anti-pic-of-a-pic glare/clipping checks, HEIC upload), local-first OCR/barcode/static-catalog identification before Gemini Vision or self-hosted Ollama, Fast Bulk Add, and background auto-sort classification are described

#### Scenario: Visitor reviews multi-source valuation and explainability offerings
- **WHEN** a visitor explores appraisal capabilities on `/` or `/features`
- **THEN** 5-metal live spot melt floors (including copper lb-to-troy-oz conversion), Goldback exchange benchmarks, PCGS/Greysheet/NumisMedia/Numista and PriceCharting/Scryfall/Pokémon TCG/PSA Pop/TAG DIG/BGS sub-grades, comp outlier trimming, raw grade estimation with grading ROI, scheduled stale re-appraisal, and manual value locks are presented

#### Scenario: Visitor reviews vaults, migration, offline PWA, and exports
- **WHEN** a visitor inspects vault management and enterprise features
- **THEN** unlimited-depth containers, multi-vault switching with Default BYOK key inheritance, shared RBAC vaults (`OWNER`/`EDITOR`/`VIEWER`), CoinSnap/Numista/PCGS/NGC CSV migration, offline coin-show PWA caching, CSV/JSON/print insurance reports, and Global Operator Admin controls are presented

#### Scenario: Native mobile apps and current roadmap shown on marketing pages
- **WHEN** a visitor views `/` or the footer roadmap link
- **THEN** native iOS and Android support is highlighted alongside the Web PWA, and no stale `"Launching Soon"` or internal `/marketing` preview links are shown

### Requirement: Four-tier SaaS and self-hosted pricing matrix
The system SHALL pass the selected plan identifier (`/register?plan=<tier>`) from self-serve pricing CTAs and provide a dedicated inquiry flow for the Dedicated Server tier.

#### Scenario: Visitor compares SaaS tiers and self-hosted option
- **WHEN** a visitor views the pricing section on `/` or navigates to `/pricing`
- **THEN** all four SaaS tiers with exact vault/item limits and pricing plus the `Self-Hosted / Open Source` card are rendered with clear `/register` call-to-action links

#### Scenario: Clicking a paid tier CTA pre-selects the plan
- **WHEN** a visitor clicks `"Start Plus"` or `"Choose Unlimited"` on `/pricing`
- **THEN** the browser navigates to `/register?plan=plus` or `/register?plan=unlimited`

### Requirement: Dedicated technical specifications and data reference page
The system SHALL display accurate Copper mass conversions, accurate `RapidOCR (ONNX Runtime)` server-side OCR attribution, 13 synchronized grading services, `1/4`–`100` Goldbacks, live or clearly badged spot rates in `MeltCalculatorCard`, and non-duplicated calculators.

#### Scenario: Collector visits specifications page
- **WHEN** a visitor or authenticated collector navigates to `/specifications` or `/specs`
- **THEN** the application renders the comprehensive specifications matrix with categorized sections for numismatics, banknotes, bullion, cards, grading slabs, vision intake, and valuation math

#### Scenario: Visitor navigates from features CTA
- **WHEN** a visitor clicks "Explore full specifications →" on `/features` or the home page
- **THEN** the application navigates directly to `/specifications` instead of reloading or linking back to `/features`

#### Scenario: Collector interacts with collapsible scale tiers
- **WHEN** a visitor selects the "Numismatics & Strikes" tab
- **THEN** the Sheldon 1–70 grading scale displays collapsible tiers (Mint State 60–70 expanded by default; AU and Circulated collapsed by default)
- **AND** the strike designations section displays the top designations with an interactive toggle to expand the full catalog

#### Scenario: Collector uses interactive live scrap melt calculator
- **WHEN** a visitor navigates to the Bullion specifications section or accesses the embedded melt calculator
- **THEN** the calculator allows selecting a precious metal (Gold, Silver, Platinum, Palladium, Copper), purity, and mass in grams or troy ounces
- **AND** computes the calculated pure metal melt value in real time

#### Scenario: Collector uses interactive grading ROI simulator
- **WHEN** a visitor inputs a raw purchase price, estimated slab grade, and grading tier fee in the Grading ROI simulator
- **THEN** the tool calculates the projected slab market uplift, net profit or loss, and break-even grade threshold

#### Scenario: Copper conversion and RapidOCR accuracy on specifications page
- **WHEN** a visitor views `/specifications`
- **THEN** Copper displays `453.59237 g` per avoirdupois pound (`28.349523125 g` per oz avdp), OCR specifies `RapidOCR (ONNX Runtime)` instead of `Tesseract WASM`, and `"All Specifications"` renders each calculator once

### Requirement: Responsive navigation and accessible WCAG controls
The system SHALL meet WCAG 2.1 Level AA contrast (`>= 4.5:1`), allow mobile pinch-to-zoom, and provide valid `role="group"`/`aria-pressed`, `role="tablist"`/`aria-selected`, and `aria-controls` semantics.

#### Scenario: Mobile visitor opens navigation drawer
- **WHEN** a visitor on a mobile viewport activates the menu toggle button
- **THEN** navigation links to `/features`, `/pricing`, `/security`, `/login`, and `/register` become visible and can be closed via button or `Escape` key

#### Scenario: Mobile viewport allows pinch-to-zoom and controls are accessible
- **WHEN** a visitor loads any page on mobile or inspects `MeltCalculatorCard` and `SpecificationsPage` tabs
- **THEN** the viewport meta omits `maximum-scale=1.0, user-scalable=no`, unit buttons use `role="group"` + `aria-pressed`, and category tabs use `role="tablist"` + `aria-selected`
