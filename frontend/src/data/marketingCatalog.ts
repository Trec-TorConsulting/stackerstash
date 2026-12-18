export const BRAND_NAME = "Stacker Stash";
export const BRAND_DOMAIN = "stackerstash.com";
export const SITE_ORIGIN = "https://stackerstash.com";
export const GITHUB_REPO_URL = "https://github.com/Trec-TorConsulting/stackerstash";
export const SUPPORT_EMAIL = "support@stackerstash.com";
export const GITHUB_RELEASES_URL = `${GITHUB_REPO_URL}/releases`;
export const GITHUB_MOBILE_URL = `${GITHUB_REPO_URL}/tree/main/mobile`;
export const APP_STORE_URL = "";
export const PLAY_STORE_URL = "";
export const DEDICATED_INQUIRY_MAILTO = `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
  "Dedicated Server inquiry",
)}&body=${encodeURIComponent(
  "Hi Stacker Stash team,\n\nI'm interested in the Dedicated Server tier ($99.99/mo).\n\nOrganization / use case:\nExpected vaults & items:\nPreferred subdomain:\n",
)}`;
export const NEWSLETTER_MAILTO = `mailto:${SUPPORT_EMAIL}?subject=${encodeURIComponent(
  "Subscribe me to Stacker Stash product updates",
)}&body=${encodeURIComponent(
  "Please add this address to the Stacker Stash changelog / product updates list.",
)}`;

/** Contracting / data-controller identity for Privacy Policy & Terms of Service. */
export const LEGAL_ENTITY_NAME = "Tor Consulting LLC";
export const LEGAL_ENTITY_DBA = "Stacker Stash";
export const LEGAL_EFFECTIVE_DATE = "2026-12-02";
export const LEGAL_POLICY_VERSION = "2026.12.02";
export const PRIVACY_EMAIL = "privacy@stackerstash.com";
export const SECURITY_EMAIL = "security@stackerstash.com";
export const LEGAL_GOVERNING_LAW = "State of Delaware, United States";
export const LEGAL_VENUE = "state and federal courts located in Delaware";

export interface SubProcessor {
  id: string;
  name: string;
  category: "Infrastructure" | "Billing" | "Email" | "Authentication" | "AI" | "Market Data";
  purpose: string;
  location: string;
  optional: boolean;
}

export const SUBPROCESSORS: SubProcessor[] = [
  {
    id: "production-hosting",
    name: "Stacker Stash production infrastructure (United States)",
    category: "Infrastructure",
    purpose: "Application hosting, PostgreSQL, Redis, and backups for the hosted SaaS",
    location: "United States",
    optional: false,
  },
  {
    id: "stripe",
    name: "Stripe, Inc.",
    category: "Billing",
    purpose: "Subscription checkout, invoicing, payment processing, and customer portal for paid tiers",
    location: "United States / global",
    optional: false,
  },
  {
    id: "resend",
    name: "Resend",
    category: "Email",
    purpose: "Account verification, invitations, billing receipts, and operational notifications",
    location: "United States",
    optional: false,
  },
  {
    id: "cloudflare-web-analytics",
    name: "Cloudflare Web Analytics",
    category: "Infrastructure",
    purpose: "Optional privacy-oriented traffic analytics beacon on public pages",
    location: "United States / global",
    optional: true,
  },
  {
    id: "sentry",
    name: "Sentry",
    category: "Infrastructure",
    purpose: "Optional error and performance monitoring when SENTRY_DSN is configured",
    location: "United States / EU",
    optional: true,
  },
  {
    id: "object-storage",
    name: "S3-compatible object storage (Cloudflare R2 or equivalent)",
    category: "Infrastructure",
    purpose: "Optional private media storage for item photos and thumbnails",
    location: "United States / global",
    optional: true,
  },
  {
    id: "google-apple-signin",
    name: "Google Sign-In & Sign in with Apple",
    category: "Authentication",
    purpose: "Optional federated sign-in identity verification when configured by the operator and chosen by the collector",
    location: "United States / global",
    optional: true,
  },
  {
    id: "google-gemini-byok",
    name: "Google Gemini (BYOK)",
    category: "AI",
    purpose: "Optional cloud vision/identification when the vault owner configures their own Gemini API key",
    location: "United States / global",
    optional: true,
  },
  {
    id: "google-gemini-platform",
    name: "Google Gemini (platform identification)",
    category: "AI",
    purpose:
      "Optional server-key identification when the vault has no vision BYOK key; photos are processed by Google for identification only and are not used as a marketing gallery",
    location: "United States / global",
    optional: true,
  },
  {
    id: "openai",
    name: "OpenAI",
    category: "AI",
    purpose: "Optional cloud vision, OCR fallback, and appraisal when the vault owner configures an OpenAI API key (BYOK)",
    location: "United States",
    optional: true,
  },
  {
    id: "anthropic",
    name: "Anthropic (Claude)",
    category: "AI",
    purpose: "Optional cloud vision and appraisal when the vault owner configures an Anthropic Claude API key (BYOK)",
    location: "United States",
    optional: true,
  },
  {
    id: "openrouter-groq",
    name: "OpenRouter / Groq (optional LLM gateways)",
    category: "AI",
    purpose: "Optional text/vision inference when configured via BYOK",
    location: "United States / global",
    optional: true,
  },
  {
    id: "market-apis",
    name: "Market & grading APIs (PCGS, Greysheet, Numista, PriceCharting, PSA, TCGplayer, Collectr, etc.)",
    category: "Market Data",
    purpose: "Optional appraisal comps, population, and spot/market lookups via owner BYOK credentials",
    location: "United States / global",
    optional: true,
  },
];

export interface AssetCategory {
  id: string;
  label: string;
  badge: string;
  summary: string;
  highlights: string[];
}

export interface FeaturePillar {
  id: string;
  title: string;
  badge: string;
  summary: string;
  bullets: string[];
}

export interface ShowcaseTab {
  id: string;
  label: string;
  headline: string;
  summary: string;
  steps: string[];
  metrics: { label: string; value: string }[];
  screenshotSrc: string;
  screenshotAlt: string;
}

export interface PricingTier {
  id: "free" | "plus" | "unlimited" | "dealer_pro" | "dedicated";
  name: string;
  price: string;
  cadence: string;
  priceNumeric: string;
  /** Annual price display (e.g. "$99"); omitted on the free tier. "Save 2 months" = 10x monthly. */
  annualPrice?: string;
  annualPriceNumeric?: string;
  summary: string;
  accent: "amber" | "sky" | "gold" | "emerald" | "violet";
  badge?: string;
  ctaLabel: string;
  features: string[];
}

export interface FaqItem {
  id: string;
  question: string;
  answer: string;
}

export interface SecurityHighlight {
  id: string;
  title: string;
  detail: string;
}

export const GRADING_SERVICES = {
  numismatic: ["PCGS", "NGC", "PMG", "PCGS Banknote", "CACG", "CAC", "ANACS", "ICG", "SEGS"],
  cards: ["PSA", "BGS", "CGC", "SGC", "TAG"],
};

export const GRADING_SERVICES_COUNT = GRADING_SERVICES.numismatic.length + GRADING_SERVICES.cards.length;

export interface NativeAppPlatform {
  id: "ios" | "android" | "pwa";
  label: string;
  badge: string;
  detail: string;
}

/** Native React Native / Expo clients (`mobile/`) shipped alongside the installable Web PWA. */
export const NATIVE_APP_PLATFORMS: NativeAppPlatform[] = [
  {
    id: "ios",
    label: "Native iOS App",
    badge: "React Native / Expo",
    detail:
      "Native camera viewfinder with haptics, Keychain-backed sessions, guided front/back intake, and full vault & portfolio dashboard.",
  },
  {
    id: "android",
    label: "Native Android App",
    badge: "React Native / Expo",
    detail:
      "Same codebase and API as iOS with Keystore-backed sessions, torch controls, multi-vault switching, and live spot prices.",
  },
  {
    id: "pwa",
    label: "Installable Web PWA",
    badge: "iOS & Desktop Install Guide",
    detail:
      "Install from any browser with an in-app iOS/desktop guide, native-parity mobile More sheet, and Workbox + IndexedDB offline snapshots for low-signal convention halls.",
  },
];

export const ASSET_PILLS = [
  "Native iOS & Android Apps + Web PWA",
  "US & World Coins (incl. Ancient)",
  "Paper Banknotes",
  "Goldbacks (1/4–100)",
  "Gold, Silver, Platinum, Palladium & Copper Bars/Rounds",
  "Trading & Collectible Cards",
  "PCGS / NGC / PMG / CACG / CAC / ANACS / ICG Slabs",
  "PSA / BGS / CGC / SGC / TAG Card Slabs",
];

export const ASSET_CATEGORIES: AssetCategory[] = [
  {
    id: "coins",
    label: "US, World & Ancient Coins",
    badge: "Numismatics",
    summary:
      "Track Morgan/Peace dollars, sovereign bullion coins, hammered ancients, mint marks, varieties, and raw vs. certified grades.",
    highlights: [
      "Year, mint mark, country, denomination, and series indexing",
      "Circulating coins in cardboard 2×2 flips framed to the coin rim",
      "PCGS/NGC graded slabs with holder + coin dual vault photos",
    ],
  },
  {
    id: "currency",
    label: "Paper Banknotes & Goldbacks",
    badge: "Currency & 24K Foil",
    summary:
      "Catalog Federal Reserve notes, Gold/Silver Certificates, world currency, and fractional 24K voluntary Goldbacks from 1/4 to 100.",
    highlights: [
      "Serial number, plate/series, and PMG / PCGS Banknote cert lookup",
      "Dedicated Goldback exchange benchmark & fractional gold math",
      "Obverse/reverse dual-side guided photo alignment",
    ],
  },
  {
    id: "bullion",
    label: "Precious-Metal Bars & Rounds",
    badge: "5 Metals",
    summary:
      "Monitor Gold, Silver, Platinum, Palladium, and Copper bars, rounds, cast pours, and Geiger slabs with accurate unit conversions.",
    highlights: [
      "Automatic ozt, gram, and copper lb-to-troy-oz normalization",
      "Live 5-metal spot quotes synced every 5 minutes",
      "Dollar-cost averaging (DCA) cost basis & Gold/Silver Ratio",
    ],
  },
  {
    id: "cards",
    label: "Trading & Collectible Cards",
    badge: "TCG & Sports",
    summary:
      "First-class support for Pokémon, Magic: The Gathering, Yu-Gi-Oh!, Disney Lorcana, One Piece, and Sports cards.",
    highlights: [
      "3:4 card camera reticle with card # / set / rarity / finish extraction",
      "PriceCharting, Scryfall, Pokémon TCG, TCGplayer, and Collectr grounding",
      "PSA Pop, TAG DIG reports, BGS sub-grades, and Beckett/SGC comps",
    ],
  },
];

export const FEATURE_PILLARS: FeaturePillar[] = [
  {
    id: "capture-forensics",
    title: "Guided Camera, Auto-Crop & Forensics",
    badge: "Capture Engine",
    summary:
      "Snap crisp obverse, reverse, or slab photos with Circle, Rectangle, and 3:4 Card reticles, 1x–3x zoom, and HEIC normalization—including coins in 2×2 flips and graded holders.",
    bullets: [
      "Live focus, glare, and highlight clipping checks before capture",
      "2×2 flip coins framed to the rim; graded slabs keep tight holder cutouts",
      "Automatic edge crop, tilt deskew, photo weight checks & identity correction",
      "Resumable uploads and anti-pic-of-a-pic screen/moire authenticity checks",
    ],
  },
  {
    id: "local-first-ai",
    title: "Local-First OCR, Corpus & Vision Cascade",
    badge: "Zero-Wait AI",
    summary:
      "Identify items locally before spending external AI tokens: barcode/QR + RapidOCR + US Mint (1793–present) & world static corpus, then tiered platform vision scans or BYOK Gemini / Ollama.",
    bullets: [
      "Monthly platform scans without a personal vision key; BYOK stays unlimited",
      "US Mint 1793–present, world coins, fractional bullion & holder corpus",
      "Fast Bulk Mode for high-volume coin, slab, and card intake",
      "Background Auto-Sort classification keeps categories organized",
    ],
  },
  {
    id: "multi-source-valuation",
    title: "Multi-Source Appraisal, Completeness & Locks",
    badge: "Valuation Engine",
    summary:
      "Combine live 5-metal spot melt floors and a daily-synced local pricing registry with grade-weighted comps, IQR outlier trimming, raw-to-slab ROI, and set completeness.",
    bullets: [
      "PCGS, Greysheet, NumisMedia, Numista, PriceCharting & TCG sources",
      "Collection Completeness reports track owned vs. missing set items",
      "Valuation freshness timestamps, spec guardrails & manual value locks",
    ],
  },
  {
    id: "containers-migration",
    title: "Hierarchical Containers & 1-Click Migration",
    badge: "Organization",
    summary:
      "Mirror physical safes, monster boxes, coin tubes, and card binders at unlimited depth with SSRF-safe CSV & photo migration.",
    bullets: [
      "Rolled-up melt and market totals on every parent container",
      "Preset mappers for CoinSnap, Numista, PCGS/NGC, and custom CSVs",
      "SSRF-hardened remote photo download with MIME & size validation",
    ],
  },
  {
    id: "multi-shared-vaults",
    title: "Multiple Vaults & Shared RBAC Collaboration",
    badge: "Multi-Vault",
    summary:
      "Separate personal stacks, family estates, and dealer inventory across dedicated vaults with role-based collaborator access.",
    bullets: [
      "Instant active vault switcher across Dashboard, Catalog, and Scan",
      "Email invitations with OWNER, EDITOR, and VIEWER permissions",
      "Owner-backed BYOK inheritance keeps collaborator API keys hidden",
    ],
  },
  {
    id: "offline-security-ops",
    title: "Native Apps, Offline PWA, Exports & Ops",
    badge: "Enterprise Ready",
    summary:
      "Take your vault to coin shows with native iOS & Android apps or the offline PWA, print insurance reports, export clean CSV/JSON, and manage via Global Admin.",
    bullets: [
      "Native iOS & Android apps (React Native / Expo) alongside the installable Web PWA",
      "IndexedDB offline item & valuation snapshots for low-signal halls",
      "CSV formula-injection protection and print-ready insurance sheets",
      "Global Operator Admin portal for user tiers and dedicated hosting",
    ],
  },
];

export const SHOWCASE_TABS: ShowcaseTab[] = [
  {
    id: "scan",
    label: "Vision Scan & Local AI",
    headline: "Identify coins, notes, slabs & cards in seconds",
    summary:
      "Guided camera capture normalizes framing—including coins in 2×2 flips and graded slabs—then runs RapidOCR, barcode decoding, static catalog lookup, and tiered platform vision or BYOK Gemini / Ollama.",
    steps: [
      "Select Circle, Rectangle, or 3:4 Card reticle and snap Front + Back (coin-in-2×2 or slab)",
      "Local RapidOCR + catalog lookup populates fields without external calls when matched",
      "Platform scans work without BYOK; optional BYOK remains unlimited and unmetered",
    ],
    metrics: [
      { label: "Identification Stages", value: "OCR -> Catalog -> Vision" },
      { label: "Grading Services", value: `${GRADING_SERVICES_COUNT} Numismatic + Card` },
      { label: "Bulk Workflow", value: "Fast Bulk Pairing" },
    ],
    screenshotSrc: "/help/web-scan.png",
    screenshotAlt: "Demo vault screenshot showing Stacker Stash guided camera capture and AI scan results",
  },
  {
    id: "valuation",
    label: "Multi-Source Appraisal",
    headline: "Transparent melt floors, comps, and grading ROI",
    summary:
      "Every valuation shows its exact melt floor, grade-weighted comp sources, IQR-trimmed outliers, valuation freshness age, and whether grading a raw item yields positive ROI.",
    steps: [
      "Live 5-metal spot quotes (Au, Ag, Pt, Pd, Cu) establish the physical melt floor",
      "Multi-source comps apply grade/condition weighting and trim statistical outliers",
      "Lock manual overrides when desired or schedule background stale re-appraisal",
    ],
    metrics: [
      { label: "Spot Metals", value: "Au / Ag / Pt / Pd / Cu" },
      { label: "Goldback Support", value: "1/4 to 100 24K" },
      { label: "Manual Control", value: "Per-Item Value Locks" },
    ],
    screenshotSrc: "/help/appraisals.png",
    screenshotAlt: "Demo vault screenshot showing precious metal melt floors and multi-source appraisal valuation",
  },
  {
    id: "vaults",
    label: "Multi-Vault & RBAC",
    headline: "Collaborate safely without sharing raw API secrets",
    summary:
      "Create isolated vaults per collection or client, invite family or team members with least-privilege roles, and inherit Owner BYOK keys securely on the server.",
    steps: [
      "Switch active vault in one click; server scopes every query via X-Workspace-Id",
      "Invite collaborators via tokenized email links as Viewer or Editor",
      "Editors scan and appraise using Owner's encrypted Fernet BYOK keys without reading them",
    ],
    metrics: [
      { label: "RBAC Roles", value: "Owner / Editor / Viewer" },
      { label: "Key Storage", value: "Fernet Encrypted BYOK" },
      { label: "Platforms", value: "iOS + Android + Web PWA" },
    ],
    screenshotSrc: "/help/share-vault.png",
    screenshotAlt: "Demo vault screenshot showing multi-vault workspace switching and role-based access control",
  },
];

export const PRICING_TIERS: PricingTier[] = [
  {
    id: "free",
    name: "Collector Vault (Free)",
    price: "$0",
    cadence: "/mo",
    priceNumeric: "0.00",
    summary: "1 Vault / 100 active items with BYOK AI and shared collaboration.",
    accent: "amber",
    ctaLabel: "Create Free Vault",
    features: [
      "1 Owned Vault",
      "Up to 100 Active Items",
      "10 platform scans / month (BYOK unlimited)",
      "Guided Scan, Spot Melt & CSV Importer",
      "Shared Vaults & Encrypted BYOK AI",
    ],
  },
  {
    id: "plus",
    name: "Plus",
    price: "$9.99",
    cadence: "/mo",
    priceNumeric: "9.99",
    annualPrice: "$99",
    annualPriceNumeric: "99.00",
    summary: "10 Vaults / Unlimited Items for growing stacks and family portfolios.",
    accent: "sky",
    ctaLabel: "Start Plus",
    features: [
      "Up to 10 Owned Vaults",
      "Unlimited Catalog Items",
      "100 platform scans / month (BYOK unlimited)",
      "Shared Collaborator Roles",
      "Owner-Backed BYOK Inheritance",
    ],
  },
  {
    id: "unlimited",
    name: "Unlimited",
    price: "$19.99",
    cadence: "/mo",
    priceNumeric: "19.99",
    annualPrice: "$199",
    annualPriceNumeric: "199.00",
    summary: "Unlimited Vaults / Unlimited Items for dealers, clubs, and estates.",
    accent: "gold",
    badge: "Most Popular",
    ctaLabel: "Choose Unlimited",
    features: [
      "Unlimited Owned Vaults",
      "Unlimited Catalog Items",
      "500 platform scans / month (BYOK unlimited)",
      "Insurance Reports & Full Backups",
      "Priority Cloud Support",
    ],
  },
  {
    id: "dealer_pro",
    name: "Dealer Pro",
    price: "$59.99",
    cadence: "/mo",
    priceNumeric: "59.99",
    annualPrice: "$599",
    annualPriceNumeric: "599.00",
    summary: "Buy desk, consignments, memos, customer CRM, and want-list matching for coin shops and shows.",
    accent: "violet",
    ctaLabel: "Start Dealer Pro",
    features: [
      "Unlimited Vaults & Items",
      "2000 platform scans / month (BYOK unlimited)",
      "Live-spot Buy Desk with ID capture & police holds",
      "Consignment & Memo-Out ledgers",
      "Customer CRM, resale certificates & want-list auto-match",
    ],
  },
  {
    id: "dedicated",
    name: "Dedicated Server",
    price: "$99.99",
    cadence: "/mo",
    priceNumeric: "99.99",
    annualPrice: "$999",
    annualPriceNumeric: "999.00",
    summary: "Dedicated Servers with Dedicated Unlimited Vaults / Unlimited Items.",
    accent: "emerald",
    ctaLabel: "Request Dedicated",
    features: [
      "Isolated Dedicated Instance",
      "Unlimited Vaults & Items",
      "5000 platform scans / month (BYOK unlimited)",
      "Custom Subdomain Hosting",
      "Dedicated DB & Media Storage",
    ],
  },
];

export const SELF_HOSTED_OPTION = {
  name: "Self-Hosted / Open Source",
  summary:
    "Deploy on Docker Compose or Kubernetes with BILLING_ENFORCE_TIERS=false for unmetered private infrastructure and local Ollama vision.",
  highlights: [
    "Full source code on GitHub under your own domain",
    "Local Ollama Vision + RapidOCR with zero cloud AI dependency",
    "Unmetered vaults and items via BILLING_ENFORCE_TIERS=false",
  ],
};

export const FAQ_ITEMS: FaqItem[] = [
  {
    id: "platform-scans",
    question: "Do I need my own Gemini key to scan a coin?",
    answer:
      "No. Free and paid tiers include a monthly platform scan allowance for identification when the vault has no vision BYOK key. Adding your own Gemini, OpenAI, Anthropic, or Ollama key keeps cloud/local vision unlimited and does not count against the platform allowance. Local OCR, cert lookup, and catalog cache hits stay free either way.",
  },
  {
    id: "byok",
    question: "How does Bring Your Own Key (BYOK) work with Shared Vaults?",
    answer:
      "Vault owners encrypt their Gemini, Ollama, PCGS, Greysheet, or TCG API keys at rest with Fernet encryption. Collaborators (Editors) in a shared vault can trigger scans and appraisals via owner-backed inheritance without ever viewing or exporting the underlying plaintext key.",
  },
  {
    id: "offline",
    question: "Can I use Stacker Stash offline at coin shows or card conventions?",
    answer:
      "Yes. Stacker Stash is an installable Progressive Web App (PWA) backed by Workbox caching and IndexedDB snapshots so you can inspect your holdings, valuations, and photos even in low-signal convention halls.",
  },
  {
    id: "mobile-apps",
    question: "Is there a native iOS or Android app?",
    answer:
      "Yes. A native React Native / Expo client for iOS and Android (source in the mobile/ directory on GitHub) shares the same API, multi-vault switching, and BYOK settings as the web app, with a native camera viewfinder, haptics, and Keychain/Keystore-backed sessions. The installable Web PWA remains available on every device.",
  },
  {
    id: "migration",
    question: "Can I import existing spreadsheets from CoinSnap, Numista, PCGS, or NGC?",
    answer:
      "Yes. The 1-click CSV Migration Wizard auto-detects presets from CoinSnap, Numista, PCGS, NGC, and custom spreadsheets, lets you preview column mappings, and safely imports external photo URLs with strict SSRF protection.",
  },
  {
    id: "self-host",
    question: "Can I self-host Stacker Stash without SaaS tier limits?",
    answer:
      "Yes. Deploy the open-source stack via Docker Compose or Kubernetes and set BILLING_ENFORCE_TIERS=false to run with unlimited vaults and items on your own server or homelab.",
  },
];

export const SECURITY_HIGHLIGHTS: SecurityHighlight[] = [
  {
    id: "tenancy",
    title: "Strict Multi-Tenant Workspace Isolation",
    detail:
      "Every API query and media access is scoped to the authenticated user's verified WorkspaceMembership role (OWNER, EDITOR, or VIEWER) via X-Workspace-Id.",
  },
  {
    id: "crypto",
    title: "Fernet-Encrypted BYOK Secrets",
    detail:
      "Third-party API tokens (Gemini, Greysheet, PCGS, Numista, PriceCharting, PSA, TCGplayer, Collectr) are encrypted with Fernet at rest and masked in API responses.",
  },
  {
    id: "media",
    title: "HMAC-Signed Media & Pillow Sanitization",
    detail:
      "Uploaded photos undergo strict size checks and Pillow raster verification (blocking SVG/HTML/spoofed files) and are served through HMAC-signed URLs.",
  },
  {
    id: "owasp",
    title: "OWASP Top 10 & SSRF/CSV Hardening",
    detail:
      "Remote CSV photo imports block loopback/private/link-local IP ranges and redirects, while CSV exports neutralize spreadsheet formula injection (=, +, -, @).",
  },
];
