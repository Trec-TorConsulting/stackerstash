# Stacker Stash User Guide & How-Tos

Customer how-tos live at https://stackerstash.com/docs. This file is the developer copy of the same product.

Welcome to **Stacker Stash** — your self-hosted or SaaS vault for tracking coins, paper currency, bullion bars, rounds, and graded slabs.

---

## Table of Contents
1. [Quick Start: Creating Your Vault](#1-quick-start-creating-your-vault)
2. [Dashboard & Live Spot Prices](#2-dashboard--live-spot-prices)
3. [Adding Items via Vision AI Scan or Presets](#3-adding-items-via-vision-ai-scan-or-presets)
4. [Migrating from CoinSnap, Numista, PCGS/NGC, or Spreadsheets](#4-migrating-from-coinsnap-numista-pcgsngc-or-spreadsheets)
5. [Organizing Storage Containers](#5-organizing-storage-containers)
6. [Appraisals, Cert Verification & Insurance Reports](#6-appraisals-cert-verification--insurance-reports)
7. [Multi-Vault Management, Shared Vaults & BYOK API Keys (Settings)](#7-multi-vault-management-shared-vaults--byok-api-keys-settings)
8. [Operator Admin (`/super-admin/`) & Global Admin Portal (`/admin`)](#8-operator-admin-super-admin--global-admin-portal-admin)
9. [Subscription Tiers & Billing](#9-subscription-tiers--billing)
10. [Stacker Stash Mobile App](#10-stacker-stash-mobile-app)

---

## 1. Quick Start: Creating Your Vault
1. Open the Stacker Stash web app (`http://localhost:5173` in local dev, or `http://localhost:8080` via Docker Compose).
2. Click **Create Vault**, enter your email, password (8+ characters), and a workspace/vault name (e.g., `"Personal Stack"`).
3. You are automatically signed into your isolated workspace.

---

## 2. Dashboard & Live Spot Prices
- **Live Spot Ticker**: Displays real-time spot prices (normalized to **USD per troy ounce**) for **Gold (`XAU`)**, **Silver (`XAG`)**, **Platinum (`XPT`)**, **Palladium (`XPD`)**, and **Copper (`HG`)**, plus the **Gold/Silver Ratio (GSR)**.
- **Automatic & Manual Refresh**:
  - The Dashboard automatically refreshes live spot prices when opened and every **5 minutes** while open.
  - Click the **refresh icon** next to the **Live Spot** header at any time to fetch fresh quotes immediately and recalculate melt values across all bullion items.
- **Note on Copper (`HG`)**: COMEX copper futures are quoted in USD/lb; Stacker Stash automatically converts them to USD/troy oz (`÷ 14.583333`) so 1 kg copper bars and 1 avdp oz copper rounds calculate accurate melt values.
- **Public Calculators (Estimates Only)**: Stacker Stash also offers free, signed-out calculators at [/tools/melt](/tools/melt), `/tools/junk-silver`, and `/tools/gsr`. Public calculator outputs are informational estimates and do not write into a vault. Product update signups on the marketing page use a double opt-in confirmation form with one-click unsubscribe.

---

## 3. Adding Items via Vision AI Scan or Presets
1. Navigate to **Scan / Add** in the top navigation bar.
2. **Option A — Quick Presets**: Pick a common bullion preset (e.g., *1 oz American Silver Eagle*, *1 kg Copper Bar*, *10 oz Geiger Silver Bar*, *1 oz Gold Buffalo*) to pre-fill weight, purity, and metal type.
3. **Option B — Guided Camera Capture**: Click **Take Photo** to open the CoinSnap-style guided viewfinder:
   - Choose a **Coin (Circle)** or **Note / Bar (Rect)** reticle and adjust **1x–3x zoom** to center the item.
   - Live framing feedback monitors brightness and edge sharpness (*"Sharp & well-lit — ready"*).
   - Capture **Front (Obverse)** followed by **Back (Reverse)** (or skip the back for single-sided bars/slabs). A native camera capture fallback is provided automatically if browser camera access is unavailable.
4. **Option C — Upload Photos**: Click **Upload Obverse / Reverse** to upload existing images.
   - **Coins & Paper Notes** require both **Front (Obverse)** and **Back (Reverse)** photos before AI identification; Bars and Slabs accept a single photo.
   - Uploaded photos undergo deeper quality and authenticity checks (resolution, blur, exposure, EXIF software/AI/screenshot markers, and screen-moiré detection). If a photo is flagged, you can review the warning and either replace the photo or click **Proceed Anyway** (which records an `OVERRIDDEN` verification badge on the item).
   - **Trading Cards**: Pick the **Trading Card** category to capture game, set, card number, and PSA/BGS/CGC/SGC grades; card prices come from PriceCharting, Pokémon TCG API, TCGplayer, or Collectr when you add those BYOK keys.
   - **Goldbacks & Silverbacks**: Choose the **Goldback** currency type to select a denomination (`1/4`, `1/2`, `1`, `2`, `5`, `10`, `25`, `50`, or `100`) and state; weight and `.9999` purity are filled automatically so melt is computed from live gold spot (1 Goldback = 1/1000 ozt).
   - **Local-First OCR & Static Corpus**: Slab labels, cert numbers, and printed text are read with on-server RapidOCR first, backed by a static reference corpus covering US Mint coins (1793–present), world coins, fractional bullion, and numismatic holders. Cert numbers and grades can be pre-filled before (or even without) a cloud Vision AI call. When that read finds a cert number, Stacker Stash looks the cert up at the grading service before any vision model, and a readable cert can resolve without sending the slab photo to Vision AI. OCR results are cached per photo, and slow AI enrichment is deferred to a background queue for fast bulk intake.
   - **Photo Weight Inspection, Identity Correction & Upload Resume**: Resumable uploads protect large or slow mobile uploads. Automated checks verify stamped weights/metals, detect cert duplicates within a vault, and support photo-based identity correction when a coin or holder was misclassified.
5. Click **Identify with AI** to auto-fill specs, metal, estimated raw grade, and market value, then click **Save Item to Vault**.
   - The **Item Details** section below photo capture starts collapsed by default and opens automatically once **Identify with AI** returns item details (you can also click **Item Details** anytime to expand it for manual entry).
   - Titles are automatically normalized for uniformity across your vault, and a background appraisal job starts immediately upon saving (you will see live appraisal progress on the item's detail page).

---

## 4. Migrating from CoinSnap, Numista, PCGS/NGC, or Spreadsheets
Stacker Stash includes an **Import / Migrate** wizard on the **Collection** page so you can bring existing collections over in seconds:

1. Export your collection as a **CSV** from your current platform:
   - **CoinSnap**: Use CoinSnap's *Export Collection (CSV via email)* feature.
   - **Numista**: Go to *My Coins -> Export -> CSV*.
   - **PCGS / NGC Set Registry**: Export inventory table to CSV.
   - **Excel / Google Sheets**: Save or download as `.csv`.
2. In Stacker Stash, open **Collection** and click **Import / Migrate CSV**.
3. Select your `.csv` file:
   - Stacker Stash **auto-detects** the source format (`CoinSnap Export`, `Numista Export`, `PCGS / NGC Registry`, `Stacker Stash Native`, or `Custom Spreadsheet`).
   - Review or adjust any **Column Mapping** dropdowns (or set columns to `— Skip —`).
   - Check the **Sample Preview** table to verify synthesized titles, metals, grades, and values.
   - *(Optional)* If your CSV contains image URLs (such as CoinSnap's `Obverse Image` / `Reverse Image`), keep **Download and attach photos** checked to import them best-effort.
4. Click **Import Items**. Stacker Stash strips currency formatting (`$1,250.00`), normalizes metal/composition strings (`"90% Silver"` → `SILVER`, `"Copper-Nickel Clad"` → `NONE`), cleans up item titles for vault uniformity, and automatically queues throttled background appraisals for newly imported items.

---

## 5. Organizing Storage Containers
1. Open **Containers** to create hierarchical physical storage locations of any depth (e.g., `Home Safe` → `Monster Box #1` → `ASE Tube A`), including optional `Location Notes`.
2. Click the edit icon on any container to rename it, change its type or parent container, or update location notes; click **View Items** to open `/collection` filtered to that container.
3. Deleting a container prompts for confirmation before removing nested child containers (stored items stay in your vault as Unassigned).

---

## 6. Appraisals, Cert Verification & Insurance Reports
- **Item Editing, Duplication & Photo Management**: On any item's detail page, click **Edit Details** to update cost basis (`purchase_price`), sold tracking (`sold_price`/`sold_date`), bullion weight/purity, tags, or trading card specs; use **Duplicate Item** to clone specs (clearing `cert_number` and sold fields); upload labeled photos (`Obverse`, `Reverse`, `Slab Label`, `Assay`, `Receipt`) and remove individual photos after confirmation.
- **Multi-Source Appraise Now**: On any item's detail page, click **Appraise Now** to run a non-blocking, concurrent appraisal pipeline:
  1. **Live Spot Melt Floor**: Immediately updates precious-metal melt value and ensures market value never drops below melt.
  2. **Numismatic Specs Enrichment**: Pulls mintage, composition, diameter, weight, edge, designer, and catalog numbers from PCGS, Numista, or AI (preserving any specs you manually edited).
  3. **Price Guides, Local Registry & Certs**: Evaluates our daily-synced local pricing registry (with spec guardrails), PCGS, Greysheet CDN, NumisMedia FMV, and official cert links (PCGS, NGC, PMG, PCGS Banknote, CACG, CAC, ANACS, ICG, SEGS).
  4. **Realized Sold Comps & Active Market Asks**: Aggregates recent eBay sold listings (or falls back to eBay Browse active asking prices when Marketplace Insights access isn't enabled), plus zero-key **Verify Comps** quick links to eBay Sold, Heritage Auctions, GreatCollections, and Stack's Bowers.
  5. **Multimodal AI Vision & Raw Grade Estimation**: Analyzes your obverse/reverse/slab photos alongside metadata (and optional Gemini Google Search grounding) to produce a price range, value drivers, collectibility thesis, and—for raw/unslabbed coins and notes—an **Estimated Grade**, likely grade range, and **Grading ROI** analysis.
- **Why It's Valued Here**: View the Melt vs. Collector Premium % bar, Low–Fair–High range, Confidence badge (`HIGH` / `MEDIUM` / `LOW`), key value drivers, and expandable Source Comparison table.
- **Collectibility & Hold Thesis**: Understand whether an item is *Bullion / Melt-Driven*, *Semi-Numismatic*, *Key Date / Scarce*, or *Numismatic*, including grading upside tips for raw coins.
- **Offline Coin-Show Mode & Installable PWA**: Viewed items, their valuation breakdowns, specs, and photos are cached locally in the PWA so you can inspect them at coin shows or local coin shops even without internet access. Use the **Install App** modal (available in the header, footer, and Settings) for step-by-step iOS Safari and desktop browser install instructions; on mobile screens, the Vault page groups filters and bulk actions behind a compact **Tools** button alongside the bottom **More** sheet.
- **Vault Reports & Collection Completeness**: Open **Reports** (`/reports`) to review sell comparisons (retail & liquidation bid vs. cost basis), metal allocation, missing-weight items, premium/cost-basis gaps, container counts, and **Collection Completeness** progress against US Mint and world set checklists.
- **Authenticated Exports & Print Reports**: On the **Collection** page, click **Export CSV**, **Export JSON**, or **Print Report** for authenticated downloads and print-ready inventory reports.

---

## 7. Multi-Vault Management, Shared Vaults & BYOK API Keys (Settings)
- **Managing Multiple Vaults**: Use the **Vault Switcher** in the sidebar/header (or **My Vaults** in **Settings**) to create isolated vaults (e.g., *Personal Stack*, *IRA Bullion*, *Trading Cards*), switch active vaults, edit vault names/descriptions/currencies, set a **Default** vault, or delete non-final vaults safely. Each vault keeps its own items, containers, dashboard totals, exports, and slab cert uniqueness.
- **Shared Vaults & Role-Based Collaboration**:
  - **Invite Collaborators**: As a vault **Owner**, open **Settings → Vault Sharing & Members** while your vault is active, enter the collaborator's email, pick a role, and click **Send Invite** (or copy/revoke pending invite links).
  - **Roles**:
    - **Owner**: Full control over items, containers, appraisals, vault settings, member invitations, and BYOK API keys.
    - **Editor (`View & Catalog`)**: Can view the vault, export reports, manage items/containers/photos/CSV imports, and run Vision AI identification & appraisals using the vault owner's encrypted credentials — without seeing or modifying owner API keys or vault configuration.
    - **Viewer (`Read-only`)**: Can browse Dashboard/Collection/Containers/Item Details, refresh spot prices, and export CSV/JSON/Insurance reports, with all write controls hidden in the UI and blocked (`403`) on the API.
  - **Joining & Leaving**: Accept or decline pending invites from the **Pending Vault Invitations** banner at the top of the app or via a shared `/invite/<token>` link (with automatic prefill and post-login redirect). Collaborators can inspect their shared role in **Settings → Shared Vault Access** and click **Leave Shared Vault** at any time.
- **Account Security**: Update your display name, change your password, review and revoke active sessions (**Active Sessions** / **Sign out all devices**), or permanently delete your account under **Profile & Account Security**. Web sessions use a short-lived 15-minute access token kept in memory paired with an HTTP-only `SameSite=Strict` refresh cookie (`stackerstash_refresh`), so refreshing the page seamlessly restores your session without storing tokens in `localStorage`. In production, TOTP MFA is enabled by default for optional collector enrollment and required for staff admin portal access; if you had an older browser session before this update, simply sign in again once.
- **Passkeys & Social Sign-In**: Collectors can register and manage WebAuthn passkeys under **Profile & Account Security → Passkeys** and sign in with them on web or native mobile. Operators can optionally enable Google Sign-In and Sign in with Apple by configuring `GOOGLE_OAUTH_CLIENT_IDS` and `APPLE_OAUTH_CLIENT_IDS` in the server environment (when unset, social buttons stay hidden). Social-only accounts can set a password or delete their account after a 5-minute step-up reauthentication ceremony.
- **BYOK Inheritance & Per-Vault Overrides**: Configure Bring-Your-Own-Key API credentials encrypted at rest in **Settings**:
  - Keys saved on your **Default** vault are automatically inherited across secondary vaults (Vision AI, appraisals, deferred AI enrichment, and Ollama auto-sort).
  - Saving a key while a secondary vault is active creates a **Vault Override**; removing that override cleanly restores inheritance from your Default vault.
- **Platform vision allowance (no BYOK required)**: When the vault has no vision BYOK key, identification and AI appraisal may use a server-held platform Gemini key. That path is metered per account owner per UTC month: **Free 10**, Plus 100, Unlimited 500, Dealer Pro 2000. Local OCR, cert lookup, image/appraisal cache hits, and gate-skipped appraisals do not consume a unit. BYOK vision keys are unlimited and unmetered. Operators set `PLATFORM_GEMINI_API_KEY` on the server only — never paste the platform key into Settings.
- **Supported BYOK providers (all 20)**, each encrypted at rest and shown only as a masked hint:
  - **Vision AI**: `GEMINI` (Gemini Vision, primary), `OPENAI_API_KEY` (OpenAI `gpt-4o-mini` vision & text, used after Gemini), `ANTHROPIC_API_KEY` (Anthropic Claude, used after OpenAI), `GROQ_API_KEY` (Groq free tier), `OPENROUTER_API_KEY` (OpenRouter free models), `OLLAMA_URL` + `OLLAMA_MODEL` (self-hosted Ollama vision fallback, e.g., `http://localhost:11434` — URLs are SSRF-validated).
  - **OpenAI & Claude setup**: create a key at [platform.openai.com/api-keys](https://platform.openai.com/api-keys) or [console.anthropic.com/settings/keys](https://console.anthropic.com/settings/keys), then paste it into the matching card under **Settings → API Keys (BYOK)**. If a provider is rate-limited (HTTP 429), Stacker Stash pauses that provider for two minutes and moves to the next one. Model names can be overridden with the `OPENAI_VISION_MODEL`, `OPENAI_TEXT_MODEL`, `ANTHROPIC_VISION_MODEL`, and `ANTHROPIC_TEXT_MODEL` environment variables (see `.env.example`).
  - **Coin & paper pricing / specs**: `PCGS` (PCGS Public API token), `GREYSHEET_KEY` + `GREYSHEET_TOKEN` (Greysheet CDN), `NUMISTA_KEY`, `NUMISMEDIA_KEY` (NumisMedia FMV).
  - **Marketplace comps**: `EBAY_CLIENT_ID` + `EBAY_CLIENT_SECRET` (eBay sold/active listings).
  - **Trading cards**: `PRICECHARTING_API_KEY`, `PSA_API_TOKEN` (PSA cert lookups), `TCGPLAYER_CLIENT_ID` + `TCGPLAYER_CLIENT_SECRET`, `COLLECTR_API_KEY` (Pokémon lookups use the keyless TCGdex API; `POKEMON_TCG_API_KEY` is retired).

---

## 8. Operator Admin (`/super-admin/`) & Global Admin Portal (`/admin`)
Stacker Stash has two distinct admin surfaces:

| Surface | URL | Who | Purpose |
| :--- | :--- | :--- | :--- |
| **Django Admin (operator)** | `/super-admin/` on the backend (`http://localhost:8000/super-admin/`) | Operator superusers | Raw database administration |
| **Global Admin Portal (in-app)** | `/admin` in the web app (`http://localhost:8080/admin`) | Staff / superuser accounts (Global Admins) | Platform overview, users, and workspaces |

There is no default admin password. To create an operator superuser for `/super-admin/`:
```bash
cd backend
.venv/bin/python manage.py createsuperuser
```

---

## 9. Subscription Tiers & Billing

Stacker Stash offers four transparent access plans while keeping **CSV import/export, BYOK AI, and Shared Vaults** enabled on every tier:

| Plan | Monthly Price | Owned Vaults | Active Items | Hosting |
| :--- | :--- | :--- | :--- | :--- |
| **Collector Vault (Free)** | `$0` | `1` vault | `100` active entries | Shared cloud |
| **Plus** | `$9.99/mo` | `10` vaults | Unlimited | Shared cloud |
| **Unlimited** | `$19.99/mo` | Unlimited | Unlimited | Shared cloud |
| **Dealer Pro** | `$59.99/mo` or `$599/yr` | Unlimited | Unlimited | Dealer Desk: Buy Desk, consignments, memos, CRM, want lists |

- **How Vaults & Items Are Counted**:
  - **Owned Vaults**: Only vaults you own count against your vault cap; shared vaults you join as an `Editor` or `Viewer` do not consume your quota.
  - **Active Items**: Each non-`SOLD` catalog entry counts as `1` item regardless of quantity (for example, a tube of `20` Silver Eagles counts as `1` active entry). Marking items `SOLD` frees active quota, and downgrading never deletes existing vaults or items.
  - **Shared Vault Quotas**: Shared vaults evaluate active-item capacity against the **vault owner's** plan tier.
- **Stripe Checkout & Billing Portal**: Open **Settings → Plan & Billing** to view live usage meters, upgrade via **Stripe Checkout**, or click **Manage Subscription** for invoices and cancellations.
- **Self-Hosted Instances (`BILLING_ENFORCE_TIERS`)**: Self-hosted operators can set `BILLING_ENFORCE_TIERS=false` in `.env` to bypass plan paywalls (displayed in Settings as **Self-Hosted Mode (Unmetered)**).

---

## 10. Stacker Stash Mobile App
The native **iOS & Android** app (`mobile/`, React Native) is a full collection client for the same backend and vaults:
- **Sign in / register / accept invites**, with sessions stored in iOS Keychain / Android Keystore and automatic `X-Workspace-Id` vault switching.
- **Guided camera** (Vision Camera) with corner brackets that follow the coin, note, slab, or card. There is no shape switcher. **Auto-Snap** is on by default: hold the phone still until the brackets turn green and the photo takes itself. The manual shutter is always there.
  - The front starts at **1x**. Auto-zoom moves to **2x** or **3x** when the item is small. You can tap a zoom pill to pin **1x**, **2x**, or **3x** for that side.
  - After the front photo, zoom returns to **1x** for the back. Flip the item during the short pause, hold still until the brackets turn green, and the back photo takes itself. **Skip Back** leaves the item single-sided.
  - Identification runs on the review screen after both photos (or after you skip the back), and nothing is saved until you confirm.
- **Vault parity**: search/filter (Coins, Bullion, Currency, Cards), item detail with photo galleries and valuation breakdown, CSV import, containers, vault management (create, edit, default, delete), shared-vault roles, and Settings for BYOK keys and billing status.
- **Offline-friendly**: an offline queue and cached queries keep the app usable at coin shows.
- **Production API**: `https://stackerstash.com` (set under **Settings → Backend Server**). For local development use your Mac's LAN address, e.g. `http://192.168.1.xxx:8000`. See [`mobile/README.md`](../mobile/README.md) for build and test instructions.

## Physical Authentication & Counterfeit Guardrails (`0.20.31`)

- Open **Verification Lab** on any item detail page (Web or Mobile) to run tolerance-checked measurements against catalog specs: weight, diameter, thickness, magnetic slide response, specific gravity (dry vs. displaced water or suspended wet weight), and Sigma/XRF notes. Acoustic ping and reed-count scoring are enabled only for issues with measured, sourced reference profiles; otherwise readings are recorded as unscored/informational.
- Results are validated server-side and summarized on each item (`PASSED`, `WARNING`, `FAILED`, `UNVERIFIED`, with `INCONCLUSIVE` recorded on logs when no check could be evaluated) so you can sort by **Recently Verified** / **Auth Status** and filter by **Physical Auth Status** or **Magnetic Response** across your vault.
- Key counterfeited dates display inline genuine mintmark and die-diagnostic callouts directly on the item reference card.

## Photograde Comparison & Strike/Surface Modifiers (`0.20.32`)

- Click **Compare Photograde** on raw coins (Web & Mobile) to view your captured obverse/reverse photos side-by-side beside clean-room `AG-3`–`MS-63` wear-progression plates with toggleable ANA-standard high-point wear zones. Saving a milestone updates `photograde_user_grade` and numeric grade ranking without overwriting certified `grade` text.
- Assign structured **Strike Designations** (`FS`, `FB`, `FSB`, `FBL`, `FH`, `DMPL`, `DPL`, `PL`, `CAM`, `DCAM`, `UCAM`), **Copper Color** (`RD`, `RB`, `BN`), **CAC Sticker** (`GREEN`, `GOLD`), **Eye Appeal**, **Slab Generation**, and multi-select **Details / Surface Problems** (`Cleaned`, `Scratched`, etc.). Both UI and API restrict designations to eligible series and suppress straight-grade MS/PF price-guide premiums on Details/problem coins.
- Sort your vault numerically (**Highest/Lowest Grade (Numeric)**) so `MS-65` > `AU-58` > `VF-20` > `G-4` (with ungraded items last), and filter by strike, color, Details flag, or CAC sticker.

## Mintage Context, Transition Alerts & Album Templates (`0.20.33`)

- Item reference cards on Web and Mobile display **Key Date Tier** (`Common`, `Semi-Key`, `Key Date`, `Conditional Rarity`), **Est. Survival (Total / MS-65)**, **MS-65 / Mintage Ratio**, live **Cert Population**, and **Transition Variant** (`1943` steel cent, `1942-P` dual-composition nickel, `1982` copper/zinc Large & Small Date, `1965–1970` 40% Kennedy half, `1979-P` SBA Wide vs. Narrow Rim).
- Browse official album templates including the full **76-slot Dansco 7070 U.S. Type Set** and **Whitman Lincoln Cent folders #1 (1909–1940) & #2 (1941–1974)** on both Web and Mobile. Empty slots display explicit **Key Date**, **Semi-Key**, **Variety**, or **Common** badges.
- Native Mobile **Albums** now includes template selection, slot grid inspection, **Auto-Match**, **What-If** upgrade simulation, and **Push Missing to Want List**; Mobile **Reports** now shows started-set **Collection Completeness** gaps with tier badges (Goldback completeness packs use official `1/4, 1/2, 1, 2, 5, 10, 25, 50, 100` denominations).

## Collector Experience Modes (`0.20.34`)

- Choose **Beginner (Guided Discovery)**, **Advanced (Attribution)**, or **Dealer View (Speed & Attribution)** from **Settings** or directly in the scan flow (Web & Mobile).
- **Beginner Mode** surfaces plain-English silver/gold melt callouts, low-mintage key-date warnings, transition-year scale/magnet prompts (`1982` cent, `1943` steel cent, `1942–1945` war nickel, `1965–1970` 40% Kennedy, `1979-P` SBA), and the **Top-10 PMD False-Alarm Checklist**.
- Mode switching is non-destructive (all saved indexed fields remain intact and visible) and free on every plan — **Dealer View** is a UI layout preference only and does not affect `Dealer Pro` Buy Desk/POS/CRM billing.

## Multi-Asset Reference & Opt-In TCG Packs (`0.20.35`)

- **Banknotes & Goldbacks:** Federal Reserve Bank districts (`A1`–`L12`) decode automatically, Star Notes check BEP print-run rarity tiers (`COMMON`, `SEMI_SCARCE`, `SCARCE`, `RARE`), US FRN signature pairings validate against Series years, and all 12 active Goldback states share exact fractional gold math (`1/4 = 0.00025`, `1/2 = 0.0005`, `1 = 0.001`, ..., `100 = 0.1` ozt).
- **Bullion Bars & Assay:** LBMA Good Delivery, sovereign mint, and boutique refiners (`PAMP Suisse`, `Valcambi`, `Perth Mint`, `Argor-Heraeus`, `Metalor`, `Engelhard`, `Johnson Matthey`, `Geiger`, `Sunshine Minting`) normalize accreditation, purities, and standard bar/assay dimensions.
- **Trading Cards:** All 9 card attributes are indexed directly on each item for fast SQL filtering/sorting, and optional facts-only **Pokémon**, **MTG**, and **Yu-Gi-Oh!** packs can be downloaded or removed locally without bloating the core app bundle.

## Offline Corpus Delta Sync & AI Confidence Gate (`0.20.36`)

- Static numismatic, banknote, refiner, and variety reference data is served from public, immutable, CDN-cacheable endpoints (`/api/corpus/manifest.json`, content-addressed chunks, compressed `.sqlite.gz`, and incremental delta patches) completely isolated from private user vault caches.
- Local/OCR identification short-circuits before Vision AI **only** when confidence is `>= 88%` and required identity fields (e.g., series + year + denomination/mintmark) are resolved. Low-confidence or incomplete matches automatically escalate (or pause offline with a one-tap **Escalate to Vision AI anyway** option when BYOK confirmation guardrails are enabled).

## Static Knowledge Corpus Uplifts #1–#6 (`0.20.38`)

- **U.S. Mintages & Survival Estimates:** `1,040` rows in `coin_master_catalog.csv` (incl. 2025–2026 Semiquincentennial releases) synced directly into `StaticNumismaticSpec` and fallback vault enrichment.
- **Opt-In TCG & Sports Card Packs:** `6` facts-only offline packs (`pokemon` 258, `mtg` 124, `yugioh` 87, `sports_nfl` 104, `sports_mlb` 100, `sports_nba` 95) served at `/api/v1/catalog/reference/tcg-packs/`.
- **World & Ancient Coinage:** `149` clean-room entries spanning 25+ countries and ancient empires (incl. 1.5 oz Austrian Silver Philharmonic, Mexico Peso/Libertad, Greece Drachma, pre/post-2016 Chinese Pandas).
- **BEP Star Notes & World Banknotes:** `651` BEP Star Note print-run rows (1928–2024 incl. `1957-B` Silver Certs & FRNs A–L) and `92` banknote rule rows.
- **Bullion Refiners & Bar Dimensions:** `242` LBMA, sovereign, boutique, Element Bar (`CP Grade 1 Titanium 1kg`, Copper), Mount Everest Mint, and fractional assay card rows matched dynamically via `lookup_refiner_stamp()`.
- **Varieties & Cert-Pop Sync:** `418` clean-room VAM/Overton/Sheldon/FS/Error-Ref rows, `37` die marker overlays, and rate-limited `manage.py sync_cert_populations` for graded slab population rollups.

### Phase 0 Wiring & Domain 10 Corpus (`0.20.39`)
- **Full Pipeline Wiring:** All compiled corpus tables (`world_ancient`, `banknotes`, `bullion_refiners`, `varieties_errors`, `coin_master_catalog`, `tcg_packs`) now sync directly into Postgres and power instant scan previews, immediate `create_item` enrichment, cached in-memory matcher snapshots, prompt-cache-safe RAG hints in Vision AI, daily Celery Beat cert-population sync (`sync-cert-populations-daily`), and live Web/Mobile offline prechecks.
- **Expanded Domain 10 Coverage (Zero static USD prices):**
  - **U.S. Coinage & Survival:** `5,277` rows spanning 1793–2026 classic series, commemoratives, pre-1933 gold, and modern bullion with survival estimates & key-date tiers.
  - **Varieties, Errors & Overlays:** `766` FS/VAM/Overton/Sheldon/Snow/Error-Ref entries and `160` mirrored SVG die-marker overlays (Web & Mobile) plus multi-service pop sync (`PCGS`, `NGC`, `CACG`, `ANACS`).
  - **BEP Star Notes & World Banknotes:** `1,450` BEP Star Note runs (`$1–$100`, 1928–2026) and `230` U.S. + 60+ world banknote security-feature rules.
  - **Bullion Refiners & Physical Specs:** `491` LBMA/sovereign/vintage pour/alternative-metal bar rows and `32` physical verification profiles (acoustic ping targets cleared until measured profiles are published).
  - **World & Ancient Coinage:** `405` taxonomy rows across 60+ countries plus Greek, Roman Imperial, Byzantine, and Medieval coinage.
  - **TCG & Sports Card Packs:** `8` opt-in facts-only packs totaling **`2,856` cards** (`pokemon`, `mtg`, `yugioh`, `sports_nfl`, `sports_mlb`, `sports_nba`, `sports_nhl`, `sports_soccer`), `163` OCR set rules, and `PSA`/`BGS`/`SGC`/`CGC`/`TAG` slab rules.

## Offline Reference Corpus & Optional Packs

Settings on web and mobile display the installed offline corpus version, last successful sync date, any sync error with a **Sync now** retry button, and optional packs (such as world coins, banknotes, cards, and varieties) that can be installed or removed without affecting your vault items.
