# public-marketing-website Specification

## Purpose
Defines the public-facing Stacker Stash marketing website at `/`, `/marketing`, `/features`, `/pricing`, `/security`, `/privacy`, and `/terms`, presenting all supported asset classes, platform capabilities, tiered SaaS and self-hosted plans, enterprise trust disclosures, and accessible navigation.

## Requirements

### Requirement: Default root landing page serves marketing site
Unauthenticated requests to `/` SHALL render the full Stacker Stash marketing landing experience by default, while keeping `/coming-soon` directly routable and supporting an explicit `coming_soon` site-mode override when configured at build time.

#### Scenario: Unauthenticated visitor opens root domain
- **WHEN** an unauthenticated visitor navigates to `/` under the default build configuration
- **THEN** the application renders the marketing landing page with primary sign-up and sign-in actions instead of the coming-soon teaser

#### Scenario: Coming-soon preview remains accessible
- **WHEN** a visitor navigates to `/coming-soon` or builds the frontend with site mode set to `coming_soon`
- **THEN** the application renders the coming-soon teaser page without error

### Requirement: Canonical public brand and verified links
All public marketing pages, headers, footers, legal notices, and metadata SHALL standardize on the canonical product name `Stacker Stash` and include only verified external links (such as the GitHub repository) without fabricated social profiles or placeholder handles.

#### Scenario: Visitor inspects public branding and footer links
- **WHEN** a visitor views the marketing header or footer
- **THEN** the branding displays `Stacker Stash` consistently and external community links resolve only to verified destinations

### Requirement: Complete supported asset class showcase
The marketing website SHALL showcase every asset category supported by the platform: US and World Coins (including Ancient), Paper Banknotes and fractional 24K Goldbacks (`1/4` through `100`), Precious-Metal Bars and Rounds (`Gold`, `Silver`, `Platinum`, `Palladium`, `Copper`), Trading and Collectible Cards (`Pokémon`, `MTG`, `Yu-Gi-Oh!`, `Disney Lorcana`, `One Piece`, `Sports`), and Certified Slabs (`PCGS`, `NGC`, `PMG`, `PCGS Banknote`, `CACG`, `ANACS`, `PSA`, `BGS`, `CGC`, `SGC`, `TAG`).

#### Scenario: Collector verifies asset class support
- **WHEN** a visitor inspects the supported assets section on `/` or `/features`
- **THEN** coins, paper banknotes, Goldbacks, bullion bars/rounds, trading/sports cards, and both numismatic and card grading slab services are explicitly presented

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

### Requirement: Interactive capability showcase and FAQ accordion
The marketing experience SHALL provide interactive workflow category tabs (or capability selector) and an expandable FAQ accordion so prospective collectors can inspect real platform workflows and answers without leaving the page.

#### Scenario: Visitor switches capability showcase tabs and expands FAQ items
- **WHEN** a visitor selects a workflow tab (such as Vision Scan, Multi-Source Appraisal, or Shared Vaults) or toggles an FAQ question
- **THEN** the active panel updates immediately to show workflow details and the FAQ panel toggles `aria-expanded` state cleanly

### Requirement: Four-tier SaaS and self-hosted pricing matrix
The system SHALL pass the selected plan identifier (`/register?plan=<tier>`) from self-serve pricing CTAs and provide a dedicated inquiry flow for the Dedicated Server tier.

#### Scenario: Visitor compares SaaS tiers and self-hosted option
- **WHEN** a visitor views the pricing section on `/` or navigates to `/pricing`
- **THEN** all four SaaS tiers with exact vault/item limits and pricing plus the `Self-Hosted / Open Source` card are rendered with clear `/register` call-to-action links

#### Scenario: Clicking a paid tier CTA pre-selects the plan
- **WHEN** a visitor clicks `"Start Plus"` or `"Choose Unlimited"` on `/pricing`
- **THEN** the browser navigates to `/register?plan=plus` or `/register?plan=unlimited`

### Requirement: Dedicated public routes for SEO and enterprise trust
The system SHALL serve complete, versioned `/privacy`, `/terms`, and `/security` pages plus `/.well-known/security.txt` meeting GDPR, CCPA/CPRA, SaaS billing, AI data-processing, and RFC 9116 vulnerability-disclosure requirements.

#### Scenario: Visitor opens enterprise security and legal disclosure routes
- **WHEN** a visitor navigates directly to `/security`, `/privacy`, or `/terms`
- **THEN** the site renders complete architecture security disclosures (tenant isolation, Fernet BYOK encryption, HMAC-signed media, OWASP protections), privacy policy, or terms of service with links back to `/register` and `/`

#### Scenario: Visitor opens specifications route
- **WHEN** a visitor navigates directly to `/specifications`
- **THEN** the site renders complete technical specifications with navigation links back to `/register` and `/`

#### Scenario: Visitor views early access and launch pages
- **WHEN** a visitor visits `/coming-soon`
- **THEN** the page displays direct sign-up and sign-in access CTAs without non-functional or unpersisted email capture forms

#### Scenario: Privacy Policy discloses GDPR, CCPA, AI, sub-processors, and offline storage
- **WHEN** a visitor views `/privacy`
- **THEN** the page displays the legal entity, effective date, privacy contact, GDPR lawful bases, CCPA/CPRA rights, sub-processor table, Gemini/AI vs. local OCR/Ollama data-flow disclosures, and `localStorage`/IndexedDB/Workbox storage notices

#### Scenario: Terms of Service includes billing, refund, liability, and governing law
- **WHEN** a visitor views `/terms`
- **THEN** the page displays the contracting legal entity, effective date, subscription billing/cancellation/refund terms for paid tiers, Acceptable Use Policy, liability limits, and governing law

#### Scenario: Security page and security.txt provide vulnerability disclosure
- **WHEN** a researcher visits `/security` or requests `/.well-known/security.txt`
- **THEN** `/security` presents a Coordinated Vulnerability Disclosure policy with `security@stackerstash.com` and `/.well-known/security.txt` serves valid RFC 9116 metadata

### Requirement: Responsive navigation and accessible WCAG controls
The system SHALL meet WCAG 2.1 Level AA contrast (`>= 4.5:1`), allow mobile pinch-to-zoom, and provide valid `role="group"`/`aria-pressed`, `role="tablist"`/`aria-selected`, and `aria-controls` semantics.

#### Scenario: Mobile visitor opens navigation drawer
- **WHEN** a visitor on a mobile viewport activates the menu toggle button
- **THEN** navigation links to `/features`, `/pricing`, `/security`, `/login`, and `/register` become visible and can be closed via button or `Escape` key

#### Scenario: Mobile viewport allows pinch-to-zoom and controls are accessible
- **WHEN** a visitor loads any page on mobile or inspects `MeltCalculatorCard` and `SpecificationsPage` tabs
- **THEN** the viewport meta omits `maximum-scale=1.0, user-scalable=no`, unit buttons use `role="group"` + `aria-pressed`, and category tabs use `role="tablist"` + `aria-selected`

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

### Requirement: Zero circular self-referencing navigation links
All navigation links, feature teasers, and section call-to-actions across the public website SHALL point to distinct destination URLs or semantic anchor targets, and SHALL NOT link to the exact same page path on which they are rendered.

#### Scenario: Visitor inspects slab specifications CTA on features page
- **WHEN** a visitor views the supported grading slabs callout on `/features`
- **THEN** the link destination points to `/specifications` rather than `/features`

### Requirement: Docs link on the public site
The public header, the mobile navigation drawer, and the site footer SHALL include a Docs link to `/docs` alongside the existing marketing links.

#### Scenario: Desktop visitor opens Docs from the header
- **WHEN** a visitor activates Docs in the public header
- **THEN** the site navigates to `/docs`

#### Scenario: Mobile visitor opens Docs from the drawer
- **WHEN** a visitor on a mobile viewport opens the menu and activates Docs
- **THEN** the site navigates to `/docs` and the drawer can still be closed with the button or Escape

### Requirement: Confirmed newsletter signup
The marketing newsletter control SHALL be a form, not a `mailto:` link. A new address SHALL stay pending until its confirmation link is opened, and the API SHALL not reveal whether the address already exists. Unsubscribe SHALL work without an account. With Resend unset, the form SHALL say signup is unavailable.

#### Scenario: New address stays pending until confirm
- **WHEN** a visitor submits a new email and has not opened the confirmation link
- **THEN** the address is stored as pending and is not counted as subscribed

#### Scenario: Confirmation completes the subscription
- **WHEN** the visitor opens a valid confirmation link
- **THEN** the address is marked subscribed and a repeat visit says it is already confirmed

#### Scenario: Marketing page does not use mailto
- **WHEN** a visitor views the newsletter control on `/`
- **THEN** the control is a form and its action is not `mailto:`

### Requirement: Capability showcase uses product screenshots
Each interactive capability showcase tab on the marketing site SHALL include at least one screenshot of the real product with alt text. Screenshots SHALL come from a demo workspace and SHALL NOT show a personal collection, an API key, a card number, or an internal hostname.

#### Scenario: Visitor opens a showcase tab
- **WHEN** a visitor selects a capability tab on `/` or `/features`
- **THEN** the panel shows a product screenshot with alt text in addition to the workflow copy

### Requirement: Native download CTAs use store listings
The marketing native-apps section SHALL use configured App Store and Play Store URLs as the primary actions when those URLs are set. An empty URL SHALL send that platform to the web app or `/docs`, not the GitHub source tree. A source link MAY stay in the footer.

#### Scenario: Store URLs are the download buttons
- **WHEN** App Store and Play Store URLs are configured and a visitor views the native apps section
- **THEN** the iOS and Android actions open those store URLs

#### Scenario: Missing store URL does not point at the source tree
- **WHEN** the Play Store URL is empty
- **THEN** the Android primary action does not use the GitHub mobile tree URL

### Requirement: Platform Gemini is an optional subprocessor
The privacy subprocessor table and the pricing or features copy that mentions scan identification SHALL distinguish platform Gemini, which Stacker Stash calls with a server key when the vault has no vision BYOK key, from customer BYOK providers. Platform Gemini SHALL be marked optional. The copy SHALL state that photos sent on that path are processed by Google for identification and are not used as a marketing gallery.

#### Scenario: Visitor reads who sees a scan
- **WHEN** a visitor opens `/privacy` after this change
- **THEN** the table includes an optional Google Gemini row for platform identification, separate from the BYOK AI row

#### Scenario: Pricing mentions the included scan allowance
- **WHEN** a visitor views `/pricing`
- **THEN** Free, Plus, Unlimited, Dealer Pro, and Dedicated show 10, 100, 500, 2000, and 5000 platform scans per month, and BYOK is described as not counted against that allowance

### Requirement: Public subprocessor names match the product
The privacy subprocessor table SHALL NOT call production a homelab or print an internal hostname. It SHALL name Stripe, Resend, Cloudflare Web Analytics, optional Sentry, and optional S3-compatible object storage, and SHALL NOT invent a processor the product does not call.

#### Scenario: Visitor reads the infrastructure row
- **WHEN** a visitor opens `/privacy`
- **THEN** the hosting row does not contain `HomeLab` or an internal cluster hostname, and it states that production infrastructure is in the United States

#### Scenario: Visitor sees the email processor
- **WHEN** a visitor reads the subprocessor table
- **THEN** transactional email is attributed to Resend, not to an unnamed "transactional email provider"

### Requirement: Marketing describes current capture and vision capabilities
Public marketing pages (`/`, `/features`, and related catalog-driven sections) SHALL describe 2×2 flip coin capture/ID, graded-slab holder plus coin vault photos, and metered platform vision scans without BYOK. Copy SHALL NOT imply cloud identification requires BYOK only after those capabilities ship.

#### Scenario: Visitor reads capture and intake offerings
- **WHEN** a visitor inspects feature pillars or showcase copy on `/` or `/features`
- **THEN** the page mentions coin-in-2×2 capture/identification and graded-slab holder plus coin photo handling alongside existing reticle and slab language

#### Scenario: Visitor understands try-without-BYOK scans
- **WHEN** a visitor reads vision or AI identification copy on `/`, `/features`, or FAQ
- **THEN** the copy states that tiered platform scans are available without a personal vision key and that BYOK remains unlimited and separate from that allowance

### Requirement: Marketing copy stays current with shipped capabilities
When a release ships or materially changes a user-visible platform capability that public marketing already covers or should cover (asset classes, capture, vision, valuation, pricing allowances), the marketing catalog and rendered pages SHALL be updated in the same change so `/`, `/features`, and `/pricing` do not advertise stale or missing behavior.

#### Scenario: Shipped capability appears on marketing pages
- **WHEN** a change lands that adds or changes a collector-facing capability listed in the marketing feature or pricing surface
- **THEN** that change also updates `marketingCatalog` (or equivalent) and any page copy so the public site reflects the shipped behavior
