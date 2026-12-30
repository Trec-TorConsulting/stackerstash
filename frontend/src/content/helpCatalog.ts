export type HelpGroup =
  | "Start"
  | "Collection"
  | "Sets"
  | "Market"
  | "Grading"
  | "Tax & Estate"
  | "Dealer"
  | "Account"
  | "Operators";

export interface HelpArticle {
  slug: string;
  title: string;
  summary: string;
  group: HelpGroup;
  headings: string[];
  steps: string[];
  whereToFind?: string;
  openPath?: string;
  tips?: string[];
  image: string;
  alt: string;
}

export const HELP_ARTICLES: HelpArticle[] = [
  {
    slug: "create-a-vault",
    title: "Create a vault",
    summary: "Open a free Stacker Stash account and name your first vault.",
    group: "Start",
    whereToFind: "stackerstash.com → Create Free Vault",
    headings: ["Create a vault", "Sign in"],
    steps: [
      "On stackerstash.com, choose Create Free Vault.",
      "Enter your email, a password of at least 8 characters, and a vault name.",
      "You land directly in your new vault. Use the vault switcher in the header later to add or switch between vaults.",
    ],
    tips: [
      "You can keep separate vaults for personal collections, family estates, or dealer shop inventory.",
    ],
    image: "/help/create-a-vault.png",
    alt: "Stacker Stash sign-up page with the create vault form",
  },
  {
    slug: "dashboard",
    title: "Read the Dashboard",
    summary: "See live 5-metal spot prices, melt value, and what your vault is worth.",
    group: "Collection",
    whereToFind: "Core → Dashboard",
    openPath: "/",
    headings: ["Dashboard", "Spot prices"],
    steps: [
      "Open Dashboard from the sidebar.",
      "Gold, silver, platinum, palladium, and copper spot prices refresh when you open the page and about every five minutes.",
      "Use the refresh control next to Live Spot when you want a fresh quote immediately.",
    ],
    tips: [
      "Use the eye icon in the top bar (Privacy blur) to hide dollar values whenever someone is looking over your shoulder.",
    ],
    image: "/help/dashboard.png",
    alt: "Dashboard with live spot prices and vault totals",
  },
  {
    slug: "vault",
    title: "Browse the Vault",
    summary: "Search and filter your coins, notes, bars, rounds, and trading cards.",
    group: "Collection",
    whereToFind: "Core → Vault",
    openPath: "/collection",
    headings: ["Vault"],
    steps: [
      "Open Vault.",
      "Search by title, or filter by Coins, Bullion, Currency, or Cards.",
      "On mobile screens, tap Tools to access filters, CSV import, exports, and bulk actions without cluttering the header.",
      "Open any item to inspect photos, specs, appraisals, and cost basis.",
    ],
    image: "/help/vault.png",
    alt: "Vault collection list with search and category filters",
  },
  {
    slug: "web-scan",
    title: "Scan with Guided Scan",
    summary: "Use Guided Scan on the web to photograph the front and the back.",
    group: "Collection",
    whereToFind: "Core → Scan / Add → Guided Scan",
    openPath: "/scan",
    headings: ["Guided Scan", "Scan"],
    steps: [
      "Open Scan / Add and choose Guided Scan.",
      "Frame the front. The guide turns green when the shot is steady.",
      "Flip the item and capture the back, or skip the back for a single-sided piece.",
      "Choose Identify with AI, review the extracted details, then save to your vault.",
    ],
    tips: [
      "Even, indirect light works best to avoid glare on slabs and bright proof coins.",
      "Scanning a full box or tube? Pick a Destination Container at the top of Scan / Add (or start via Scan into box in Containers) — it stays selected across Save & Scan Next.",
    ],
    image: "/help/web-scan.png",
    alt: "Guided Capture on the web, front step, with 1x selected and the coin circle",
  },
  {
    slug: "iphone-scan",
    title: "Scan on iPhone",
    summary: "The iPhone Scan starts at 1x. The back photo starts at 1x again.",
    group: "Collection",
    whereToFind: "iOS App → Scan",
    headings: ["Scan", "1x", "2x", "3x"],
    steps: [
      "Open Scan. The front starts at 1x. Tap 1x, 2x, or 3x if you want to pin a zoom for that side.",
      "Hold still. When the brackets turn green, the photo is taken.",
      "Flip the item. Zoom returns to 1x for the back, then the photo is taken when the brackets turn green.",
      "Review the item before anything is saved. Skip Back if you only need one side.",
    ],
    image: "/help/iphone-scan.png",
    alt: "iPhone capture, front step, with 1x selected and the corner guides",
  },
  {
    slug: "presets",
    title: "Add an item from a preset",
    summary: "Start from a one-tap stacker preset, first-run checklist, or Junk Silver calculator.",
    group: "Collection",
    whereToFind: "Core → Scan / Add",
    openPath: "/scan",
    headings: ["Presets", "First-run checklist", "Theme"],
    steps: [
      "On an empty Dashboard, use the first-run checklist to add an item, import a CSV, add an optional vision key, or load the 5-item sample set.",
      "On Scan / Add, pick a one-tap preset such as 1 oz American Silver Eagle, 1 oz Canadian Silver Maple, 10 oz Silver Bar, $10 Face 90% Constitutional Silver, 1/10 oz Gold Eagle, or 1 Goldback.",
      "Weight, metal, and purity prefill automatically — review and save when ready. You can also switch between Light, Dark, and System appearance in Settings.",
    ],
    image: "/help/presets.png",
    alt: "Junk Silver calculator with a coin-type preset and pre-fill intake",
  },
  {
    slug: "upload-photos",
    title: "Upload photos and identify",
    summary: "Bring photos you already have and let Identify with AI fill the form.",
    group: "Collection",
    whereToFind: "Core → Scan / Add",
    openPath: "/scan",
    headings: ["Upload", "Identify"],
    steps: [
      "On Scan / Add, upload the front and the back for a coin or note (resumable uploads protect slow mobile connections).",
      "Bars and slabs can be saved from one photo; 2×2 flips frame the coin inside the holder and slabs keep a tight holder cutout.",
      "Monthly platform vision scans work without a personal API key, backed by local RapidOCR and our US Mint (1793–present) and world reference corpus.",
      "Choose Identify with AI, review any photo weight or identity checks, then save the item.",
    ],
    image: "/help/upload-photos.png",
    alt: "Photo upload controls for the front and back of an item",
  },
  {
    slug: "edit-item",
    title: "Edit an item",
    summary: "Change cost, photos, and specs after the item is in the vault.",
    group: "Collection",
    whereToFind: "Core → Vault → Select item",
    openPath: "/collection",
    headings: ["Edit an item"],
    steps: [
      "Open the item from the Vault.",
      "Choose Edit Details to update purchase price, metal, fine weight, tags, or card specs.",
      "Add or remove photos. Duplicate Item copies the specs into a new draft for fast batch entry.",
    ],
    tips: [
      "Recording a purchase price and fine weight unlocks accurate Market vs. Cost comparisons inside Tools → Reports.",
    ],
    image: "/help/edit-item.png",
    alt: "Item detail page with edit and photo controls",
  },
  {
    slug: "import-csv",
    title: "Import a CSV",
    summary: "Bring a CoinSnap, Numista, PCGS, NGC, or spreadsheet export into the vault.",
    group: "Collection",
    whereToFind: "Core → Vault → Import / Migrate CSV",
    openPath: "/collection",
    headings: ["Import"],
    steps: [
      "Export a CSV from your old app or spreadsheet.",
      "Open Vault and choose Import / Migrate CSV.",
      "Check the detected columns and sample rows, then confirm the import.",
    ],
    image: "/help/import-csv.png",
    alt: "Import wizard ready to choose a CSV file",
  },
  {
    slug: "containers",
    title: "Organize Containers",
    summary: "Match the digital vault to the safe, box, and tube on your shelf.",
    group: "Collection",
    whereToFind: "Tools → Containers",
    openPath: "/containers",
    headings: ["Containers"],
    steps: [
      "Open Containers and add a place such as Home Safe or Slab Box 01, optionally nesting boxes or tubes inside a parent safe.",
      "Click Scan into box on any container to open Scan / Add with that container pre-selected — it stays pinned across Save & Scan Next and batch photo uploads.",
      "Click Add Items on any container to search and move existing vault items into it (or bulk-move items from Vault), and use View Items to inspect rolled-up totals.",
    ],
    tips: [
      "Generate printable QR stickers or NFC tags for any container in Settings → Emergency & Security.",
      "You can also pick or create a Destination Container directly at the top of Scan / Add before taking photos.",
    ],
    image: "/help/containers.png",
    alt: "Containers page with the add form and no containers yet",
  },
  {
    slug: "appraisals",
    title: "Run appraisals",
    summary: "Refresh melt, price guides, and sold comps for one item.",
    group: "Collection",
    whereToFind: "Core → Vault → Select item → Appraise Now",
    openPath: "/collection",
    headings: ["Appraisals"],
    steps: [
      "Open the item from your Vault.",
      "Choose Appraise Now.",
      "Read live melt, the daily-synced local pricing registry with spec guardrails, cert links (PCGS, NGC, PMG, PCGS Banknote, CACG, CAC, ANACS, ICG, SEGS), and sold comps. Estimates stay clearly labeled as estimates.",
    ],
    image: "/help/appraisals.png",
    alt: "Item appraisal panel with melt and a value range",
  },
  {
    slug: "share-vault",
    title: "Share a vault",
    summary: "Invite someone as an Owner, Editor, or read-only Viewer.",
    group: "Account",
    whereToFind: "Settings → Vaults & Sharing",
    openPath: "/settings?tab=vaults",
    headings: ["Sharing", "Roles"],
    steps: [
      "Open Settings, then switch to the Vaults & Sharing tab.",
      "Enter their email and choose Owner, Editor, or Viewer.",
      "They accept the invite from the banner or the link you send.",
    ],
    tips: [
      "Viewer members can read the Dashboard, Vault, and Tools → Reports without being able to edit or delete any items.",
    ],
    image: "/help/share-vault.png",
    alt: "Vault sharing settings with an email invite",
  },
  {
    slug: "plans-billing",
    title: "Plans and billing",
    summary: "See your plan, compare tiers, upgrade, or open the billing portal.",
    group: "Account",
    whereToFind: "Settings → Billing & Plans",
    openPath: "/settings?tab=billing",
    headings: ["Billing", "Plans"],
    steps: [
      "Open Settings, then select the Billing & Plans tab.",
      "Compare Free, Plus, Unlimited, Dealer Pro, and Dedicated tiers.",
      "Upgrade there, or manage an existing subscription in the billing portal.",
    ],
    image: "/help/plans-billing.png",
    alt: "Plan and billing settings with the current plan",
  },
  {
    slug: "albums",
    title: "Build Albums",
    summary: "Browse 59 official registry templates (2,771 slots) by type section and track set completion.",
    group: "Sets",
    whereToFind: "Tools → Albums",
    openPath: "/albums",
    headings: ["Albums", "Templates", "Registry"],
    steps: [
      "Open Tools → Albums.",
      "Browse 59 official templates grouped into high-level type sections: U.S. Coins (with denomination drill-down for Cents, Nickels, Dimes, Quarters, Half Dollars, and Dollars), Sovereign Bullion, U.S. Paper & Goldbacks, World Coins, and Trading Cards.",
      "Create an album from a template or start a custom slot list. Matching items from your vault auto-fill slots and update your cross-slab registry score.",
      "Sync any missing slots directly to your Want-List with one click.",
    ],
    tips: [
      "PCGS, NGC, CACG, ANACS, PMG, PSA, BGS, CGC, and raw items are all scored on a unified scale.",
    ],
    image: "/help/albums.png",
    alt: "Albums page ready to create a set from a template",
  },
  {
    slug: "want-list",
    title: "Keep a Want-List",
    summary: "Track pieces you still want and what you would trade.",
    group: "Sets",
    whereToFind: "Tools → Want-List",
    openPath: "/wantlist",
    headings: ["Want-List"],
    steps: [
      "Open Want-List.",
      "Add the coin, note, or card you are looking for — or sync missing slots straight from an Album.",
      "Mark pieces you would trade when you are ready to deal.",
    ],
    image: "/help/want-list.png",
    alt: "Want-List form with a sample target and an empty list",
  },
  {
    slug: "alerts",
    title: "Set Alerts",
    summary: "Get notified when spot or the gold/silver ratio crosses a line you set.",
    group: "Market",
    whereToFind: "Core → Alerts",
    openPath: "/alerts",
    headings: ["Alerts"],
    steps: [
      "Open Alerts.",
      "Choose a metal or the gold/silver ratio and the target price that should notify you.",
      "Turn the alert off or remove it once it triggers or you no longer need it.",
    ],
    image: "/help/alerts.png",
    alt: "Price Alerts form for a silver spot rule, with no rules saved",
  },
  {
    slug: "deal-finder",
    title: "Use Deal Finder",
    summary: "Look for bullion priced near melt and dealers that match your list.",
    group: "Market",
    whereToFind: "Tools → Deal Finder",
    openPath: "/deals",
    headings: ["Deal Finder"],
    steps: [
      "Open Deal Finder.",
      "Review listings next to live melt value and premiums.",
      "Open a shop or quote when you want to follow up.",
    ],
    image: "/help/deal-finder.png",
    alt: "Deal Finder set to 1 oz American Silver Eagle with no fresh offers",
  },
  {
    slug: "submissions",
    title: "Send grading Submissions",
    summary: "Stage, track, edit, cancel, reopen, or delete batches across all 11 grading services.",
    group: "Grading",
    whereToFind: "Tools → Submissions",
    openPath: "/submissions",
    headings: ["Submissions", "NFC"],
    steps: [
      "Open Tools → Submissions and pick any of the 11 services: PCGS, NGC, CACG, ANACS, PMG, PCGS Banknote, PSA, BGS, CGC, SGC, or Other.",
      "Select one or more vault items (use Add to batch to stage multiple lines), enter optional submission #, tier, declared value, and fees, then click Create.",
      "Use the status filter tabs (All, Active, Returned, Cancelled) and quick-advance buttons (Mark ready → Mark shipped → At service) to follow each batch. Print a packing list anytime.",
      "Click Edit to update fees, dates, notes, or add/remove lines on open batches. Click Cancel batch (and Reopen later if needed) when plans change, or Delete to permanently remove a batch.",
      "When a line returns, click Complete return with the final grade and cert number to roll grading, shipping, insurance, and handling fees into that item's cost basis.",
    ],
    tips: [
      "Deleting a submission batch never deletes your vault items. If a line already returned, its grade, cert number, and rolled-up cost basis remain safely on the item.",
      "On NFC-capable phones (Chrome Android), use Scan Gold Shield to tap a PCGS slab and verify matching vault records.",
    ],
    image: "/help/submissions.png",
    alt: "Grading Submissions form for a new PCGS batch",
  },
  {
    slug: "group-grading",
    title: "Split a Group Grading batch",
    summary: "Share one submission with other collectors and split shared fees fairly.",
    group: "Grading",
    whereToFind: "Tools → Group Grading",
    openPath: "/group-grading",
    headings: ["Group Grading"],
    steps: [
      "Open Tools → Group Grading.",
      "Create a batch hub and share the invite token with participating collectors.",
      "Each collector adds their own items without exposing the rest of their private vault, and shared shipping/insurance splits stay itemized on the ledger.",
    ],
    image: "/help/group-grading.png",
    alt: "Group Grading hub with host and invite forms",
  },
  {
    slug: "verify-lab",
    title: "Use the Verify Lab",
    summary: "Check dimensions, weight, ping acoustics, and authenticity before you rely on a listing.",
    group: "Grading",
    whereToFind: "Tools → Verify Lab",
    openPath: "/verification",
    headings: ["Verify Lab"],
    steps: [
      "Open Verify Lab.",
      "Pick a vault item and follow the physical verification checks for that piece.",
      "Save the verification result with the item to keep an audit trail.",
    ],
    image: "/help/verify-lab.png",
    alt: "Verification Lab ready to select a vault item",
  },
  {
    slug: "tax-center",
    title: "Use the Tax Center",
    summary: "Review realized gains and losses and export a Form 8949 style report.",
    group: "Tax & Estate",
    whereToFind: "Tools → Tax Center",
    openPath: "/tax",
    headings: ["Tax Center"],
    steps: [
      "Open Tax Center.",
      "Choose the tax year and lot-accounting method you use.",
      "Export the report for your CPA or records. This tool is informational and not tax advice.",
    ],
    image: "/help/tax-center.png",
    alt: "Tax Center with a year summary and export",
  },
  {
    slug: "insurance",
    title: "Build an Insurance packet",
    summary: "Generate scheduled inventory packets and an executor liquidation guide.",
    group: "Tax & Estate",
    whereToFind: "Tools → Insurance",
    openPath: "/insurance",
    headings: ["Insurance"],
    steps: [
      "Open Tools → Insurance.",
      "Configure your carrier threshold, policy details, and estate contacts.",
      "Download the Insurance Packet ZIP, Executor Guide PDF, or Step-Up Basis report. Review all values before sending.",
    ],
    image: "/help/insurance.png",
    alt: "Insurance page ready to build a packet",
  },
  {
    slug: "emergency",
    title: "Set up Emergency access",
    summary: "Configure Dead Man's Switch beneficiaries, safe QR/NFC tags, and client-side encryption.",
    group: "Tax & Estate",
    whereToFind: "Settings → Emergency & Security",
    openPath: "/settings?tab=emergency",
    headings: ["Emergency", "Emergency & Security", "Beneficiaries", "NFC"],
    steps: [
      "Open Settings and select the Emergency & Security tab (direct /emergency links from alert emails also work).",
      "Under Beneficiaries (Dead Man's Switch), add a spouse, executor, or trusted contact with a 7, 14, or 30-day safety waiting period, then use Copy token to share their claim token securely.",
      "You receive immediate and midpoint email alerts if anyone submits an access request and can click Deny at any time. Use Remove to revoke a beneficiary.",
      "Create Physical Safe & Container Tags (QR sticker PDFs or NFC chips) so trusted contacts can inspect contents offline, and optionally check Biometric Lock or enable AES-256-GCM vault encryption with a Decoy PIN.",
    ],
    tips: [
      "Store printed instructions, claim tokens, and your Insurance & Estate Kit somewhere a trusted person can physically find them.",
    ],
    image: "/help/emergency.png",
    alt: "Emergency access setup for a trusted person",
  },
  {
    slug: "dealer-desk",
    title: "Work the Dealer Desk",
    summary: "Full Buy Desk, Consignments with inline consignor creation, Memos, CRM, Want Lists, and Settings.",
    group: "Dealer",
    whereToFind: "Dealer → Dealer Desk",
    openPath: "/dealer",
    headings: ["Dealer Desk", "Buy Desk", "Consignments", "Memos", "Resale"],
    steps: [
      "Open Dealer → Dealer Desk (requires the Dealer Pro plan). Use the top KPI strip to monitor Buy Volume, Active Consignments, Open Memos, and CRM counts.",
      "In Buy Desk, calculate live 5-metal payouts for scrap gold, sterling, junk silver, bullion, and slabs, parse PDF417 driver's license barcodes, apply trade-in offsets/payment methods, and release police holds with an owner audit reason.",
      "In Consignments, click + New consignor right next to the dropdown to create and auto-select a consignor inline. Set commission % or a flat fee, reserve price, filter by status, run Batch Settle All Pending, and export CSV/PDF statements.",
      "In Memos, use + New dealer inline, filter by overdue status, mark sight-seen, return, or invoice items. In Customers, search/filter profiles, edit details, and manage State Resale Tax-Exempt Certificates under Certs & History.",
      "In Want Lists, scan inventory for matches, pause/resume wants, and click Reserve item. Use the Settings tab to configure default payout %s, police hold days, and ID retention days.",
    ],
    tips: [
      "Police hold locks prevent premature sales on Buy Desk items until the hold date passes or an owner overrides with an audit reason.",
    ],
    image: "/help/dealer-desk.png",
    alt: "Dealer Desk explaining that Dealer Pro is required",
  },
  {
    slug: "pos",
    title: "Ring a sale in POS",
    summary: "Full Coin Shop & Coin Show register with inventory grid, parked sales, resale certs, cash change, and shift X-reports.",
    group: "Dealer",
    whereToFind: "Dealer → POS",
    openPath: "/pos",
    headings: ["POS", "Register", "Sales & Shift", "Label Studio", "TV Boards"],
    steps: [
      "Open Dealer → POS (requires Dealer Pro). On the Register tab, scan SKU/cert barcodes, use camera scan, or tap items directly from the searchable, filterable Inventory grid.",
      "Use Show costs / Hide costs to keep ciphered dealer cost codes private from customers across the counter. Apply 5% off / 10% off quick discounts or click Park sale to hold a cart and serve the next buyer.",
      "Attach a CRM Customer at checkout to automatically verify their resale tax-exempt certificate, apply US state bullion sales tax rules and trade-in credits, and split tenders across Cash, Card (with optional surcharge), Check, Zelle, or Wire.",
      "Use Exact, $20, $50, or $100 quick-cash buttons (or enter Cash received) to see exact Change due. Sales work offline in IndexedDB and sync automatically when connectivity returns.",
      "Check the Sales & Shift tab for X-report KPIs (Gross Sales, Sales Tax, Card Surcharges, Trade-In Credits, Flagged), synced ledger search, PDF receipts, and Export Shift CSV. Use Label Studio and Setup for thermal labels, Staff PINs, and Live Shop TV Boards.",
    ],
    tips: [
      "Cost codes stay hidden by default on the Register grid so customers can never see your cost basis at the table.",
    ],
    image: "/help/pos.png",
    alt: "Point of sale screen explaining that Dealer Pro is required",
  },
  {
    slug: "settings",
    title: "Change Settings and BYOK keys",
    summary: "Manage Profile & Account, Vaults & Sharing, Emergency & Security, API Keys (BYOK), and Billing & Plans.",
    group: "Account",
    whereToFind: "Account → Settings",
    openPath: "/settings",
    headings: ["Settings", "BYOK", "API Keys"],
    steps: [
      "Open Settings from the sidebar. Five tabs organize every control: Profile & Account, Vaults & Sharing, Emergency & Security, API Keys (BYOK), and Billing & Plans.",
      "Use Profile & Account for your name, password, 2FA/passkeys, and Light/Dark/System theme.",
      "Add optional AI provider keys in API Keys (BYOK). Only masked hints are displayed — never your full secret key.",
    ],
    image: "/help/settings.png",
    alt: "Settings opened on Plan and Billing for the free Collector Vault",
  },
  {
    slug: "privacy-showcase",
    title: "Hide values and share a showcase",
    summary: "Blur prices at a show, or publish a clean share link that leaves costs and notes off.",
    group: "Account",
    whereToFind: "Header Privacy Toggle · Settings → Vaults & Sharing",
    openPath: "/settings?tab=vaults",
    headings: ["Privacy blur", "Showcase"],
    steps: [
      "Toggle Privacy blur in the app header when browsing at a coin show or table.",
      "Create a public showcase in Settings → Vaults & Sharing when you want a link others can browse.",
      "Public showcase links never expose your purchase cost or private notes.",
    ],
    image: "/help/privacy-showcase.png",
    alt: "Dashboard with Privacy on, hiding the vault totals",
  },
  {
    slug: "self-host",
    title: "Self-host Stacker Stash",
    summary: "Run your own copy with Docker Compose or Kubernetes. Cluster hostnames stay in private runbooks.",
    group: "Operators",
    headings: ["Self-host"],
    steps: [
      "Copy .env.example to .env and start Docker Compose from the repository README.",
      "Open the web app on your machine and create the first account.",
      "For a production cluster, follow the operator runbook in the repository. Do not put internal hostnames in a public ticket.",
    ],
    image: "/help/self-host.png",
    alt: "Pricing page self-host card for Docker Compose or Kubernetes",
  },
  {
    slug: "billing-operations",
    title: "Run billing operations",
    summary: "Where an operator checks Stripe and store billing. No card numbers belong here.",
    group: "Operators",
    headings: ["Billing operations"],
    steps: [
      "Customers change their own plan under Settings → Billing & Plans.",
      "Operators reconcile the store webhooks listed in the billing checklist in the repository.",
      "Never paste a live card number or a secret key into this help page.",
    ],
    image: "/help/billing-operations.png",
    alt: "Plan and billing settings for the free Collector Vault, with no card shown",
  },
  {
    slug: "api",
    title: "Read the API",
    summary: "The HTTP API is documented at /api/v1/docs. Do not paste keys into help.",
    group: "Operators",
    headings: ["API"],
    steps: [
      "Signed-in developers open the API docs at /api/v1/docs.",
      "Send the workspace id header described in the docs.",
      "Keep tokens in a password manager. This help article never asks you to paste one.",
    ],
    image: "/help/api.png",
    alt: "Developer and integrations settings with no active API keys",
  },
  {
    slug: "metal-weight",
    title: "Metal weight",
    summary: "Gold, silver, platinum, palladium, copper, Goldbacks, and Silverbacks keep a weight. Ordinary paper does not.",
    group: "Collection",
    whereToFind: "Core → Vault",
    openPath: "/collection",
    headings: ["Weight", "Goldbacks", "Silverbacks"],
    steps: [
      "Open the vault. Metal items display their entered weight and calculated fine troy ounces.",
      "Goldbacks and Silverbacks are currency containing precious metal, so they keep a fine weight. Ordinary fiat notes do not.",
      "Any priced metal item missing a fine weight is flagged as incomplete in Tools → Reports instead of silently counting as $0.00.",
    ],
    image: "/help/vault.png",
    alt: "Vault collection list with search and category filters",
  },
  {
    slug: "vault-reports",
    title: "Vault reports",
    summary: "Executive read-only analytics: melt allocation, storage audit, market vs. cost, data hygiene, and CSV/PDF export.",
    group: "Tax & Estate",
    whereToFind: "Tools → Reports",
    openPath: "/reports",
    headings: ["Reports", "Sell", "Completeness", "Analytics"],
    steps: [
      "Open Tools → Reports. Every signed-in member — including read-only Viewers — can open these analytics with zero edit controls.",
      "Scan the 4-card KPI strip (Vault Market Value, Bullion Melt Value, Above Purchase Cost, and Data Health & Gaps), then filter by section tab (All Sections, Metals & Storage, Market vs. Cost, Gaps & Health, Collections) or live item search.",
      "Inspect the Metal Allocation stacked bar chart, Storage & Containers Audit, ranked Market vs. Cost Comparison (explicitly labeled as a comparison, not a sell instruction), and Premium vs. Under-Melt filter pills.",
      "Review Missing Fine Weight, Missing Cost Basis, Vault Review & Health flags, and Collection Completeness progress bars. Click any item title to jump directly to it.",
      "Use Export CSV or Print / PDF at the top for instant reporting, or follow the Official Exports cards to Tax export and Insurance packet.",
    ],
    tips: [
      "Adding fine weights and purchase prices to flagged items immediately makes your melt share and market-vs-cost rankings more accurate.",
    ],
    image: "/help/dashboard.png",
    alt: "Dashboard with live spot prices and vault totals",
  },
  {
    slug: "install-pwa",
    title: "Install the web app (PWA)",
    summary: "Add Stacker Stash to your iPhone, Android, or desktop home screen for offline coin-show mode.",
    group: "Start",
    whereToFind: "Header / Footer / Settings → Install App",
    openPath: "/settings",
    headings: ["Install", "PWA", "iPhone"],
    steps: [
      "Open the Install App button in the header, footer, or Settings (or in the mobile More sheet).",
      "On iPhone Safari, tap Share and then Add to Home Screen; on desktop Chrome or Edge, accept the browser install prompt.",
      "Viewed items, valuations, photos, and offline POS queues stay cached for low-signal coin shows.",
    ],
    image: "/help/dashboard.png",
    alt: "Dashboard with live spot prices and vault totals",
  },
];

export const HELP_GROUPS: HelpGroup[] = [
  "Start",
  "Collection",
  "Sets",
  "Market",
  "Grading",
  "Tax & Estate",
  "Dealer",
  "Account",
  "Operators",
];

export function helpArticlePath(slug: string): string {
  return `/docs/${slug}`;
}

export function findHelpArticle(slug: string): HelpArticle | undefined {
  return HELP_ARTICLES.find((article) => article.slug === slug);
}

export function searchHelpArticles(query: string): HelpArticle[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return HELP_ARTICLES;
  return HELP_ARTICLES.filter((article) => {
    const haystack = [
      article.title,
      article.summary,
      article.whereToFind ?? "",
      ...article.headings,
      ...article.steps,
      ...(article.tips ?? []),
    ]
      .join("\n")
      .toLowerCase();
    return haystack.includes(needle);
  });
}
