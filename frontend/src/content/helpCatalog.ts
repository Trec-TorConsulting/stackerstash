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
  image: string;
  alt: string;
}

export const HELP_ARTICLES: HelpArticle[] = [
  {
    slug: "create-a-vault",
    title: "Create a vault",
    summary: "Open a free Stacker Stash account and name your first vault.",
    group: "Start",
    headings: ["Create a vault", "Sign in"],
    steps: [
      "On stackerstash.com, choose Create Free Vault.",
      "Enter your email, a password of at least 8 characters, and a vault name.",
      "You land in that vault. Use the vault switcher later if you add another one.",
    ],
    image: "/help/create-a-vault.png",
    alt: "Stacker Stash sign-up page with the create vault form",
  },
  {
    slug: "dashboard",
    title: "Read the Dashboard",
    summary: "See live spot prices, melt, and what your vault is worth.",
    group: "Collection",
    headings: ["Dashboard", "Spot prices"],
    steps: [
      "Open Dashboard from the sidebar.",
      "Gold, silver, platinum, palladium, and copper spot prices refresh when you open the page and about every five minutes.",
      "Use the refresh control next to Live Spot when you want a new quote now.",
    ],
    image: "/help/dashboard.png",
    alt: "Dashboard with live spot prices and vault totals",
  },
  {
    slug: "vault",
    title: "Browse the Vault",
    summary: "Search and filter the collection of coins, notes, bars, and cards.",
    group: "Collection",
    headings: ["Vault"],
    steps: [
      "Open Vault.",
      "Search by title, or filter by Coins, Bullion, Currency, or Cards.",
      "On mobile screens, tap Tools to access filters, CSV import, exports, and bulk actions without cluttering the header.",
      "Open an item to see photos, specs, and value.",
    ],
    image: "/help/vault.png",
    alt: "Vault collection list with search and category filters",
  },
  {
    slug: "web-scan",
    title: "Scan with Guided Scan",
    summary: "Use Guided Scan on the web to photograph the front and the back.",
    group: "Collection",
    headings: ["Guided Scan", "Scan"],
    steps: [
      "Open Scan / Add and choose Guided Scan.",
      "Frame the front. The guide turns green when the shot is steady.",
      "Flip the item and capture the back, or skip the back for a single-sided piece.",
      "Identify with AI, check the details, then save.",
    ],
    image: "/help/web-scan.png",
    alt: "Guided Capture on the web, front step, with 1x selected and the coin circle",
  },
  {
    slug: "iphone-scan",
    title: "Scan on iPhone",
    summary: "The iPhone Scan starts at 1x. The back photo starts at 1x again.",
    group: "Collection",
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
    summary: "Bring photos you already have and let identify fill the form.",
    group: "Collection",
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
    headings: ["Edit an item"],
    steps: [
      "Open the item from the Vault.",
      "Choose Edit Details to update purchase price, metal, tags, or card specs.",
      "Add or remove photos. Duplicate Item copies the specs into a new draft.",
    ],
    image: "/help/edit-item.png",
    alt: "Item detail page with edit and photo controls",
  },
  {
    slug: "import-csv",
    title: "Import a CSV",
    summary: "Bring a CoinSnap, Numista, PCGS, NGC, or spreadsheet export into the vault.",
    group: "Collection",
    headings: ["Import"],
    steps: [
      "Export a CSV from your old app or spreadsheet.",
      "Open Vault and choose Import / Migrate CSV.",
      "Check the detected columns and the sample rows, then import.",
    ],
    image: "/help/import-csv.png",
    alt: "Import wizard ready to choose a CSV file",
  },
  {
    slug: "containers",
    title: "Organize Containers",
    summary: "Match the vault to the safe, box, and tube on your shelf.",
    group: "Collection",
    headings: ["Containers"],
    steps: [
      "Open Containers.",
      "Add a place such as Home Safe, then a box or tube inside it.",
      "Use View Items to see what is stored there.",
    ],
    image: "/help/containers.png",
    alt: "Containers page with the add form and no containers yet",
  },
  {
    slug: "appraisals",
    title: "Run appraisals",
    summary: "Refresh melt, price guides, and sold comps for one item.",
    group: "Collection",
    headings: ["Appraisals"],
    steps: [
      "Open the item.",
      "Choose Appraise Now.",
      "Read live melt, the daily-synced local pricing registry with spec guardrails, cert links (PCGS, NGC, PMG, PCGS Banknote, CACG, CAC, ANACS, ICG, SEGS), and sold comps. Estimates stay labeled as estimates.",
    ],
    image: "/help/appraisals.png",
    alt: "Item appraisal panel with melt and a value range",
  },
  {
    slug: "share-vault",
    title: "Share a vault",
    summary: "Invite someone as an editor or a viewer.",
    group: "Account",
    headings: ["Sharing", "Roles"],
    steps: [
      "Open Settings, then Vault Sharing.",
      "Enter their email and choose Owner, Editor, or Viewer.",
      "They accept the invite from the banner or the link you send.",
    ],
    image: "/help/share-vault.png",
    alt: "Vault sharing settings with an email invite",
  },
  {
    slug: "plans-billing",
    title: "Plans and billing",
    summary: "See your plan, upgrade, or open the billing portal.",
    group: "Account",
    headings: ["Billing", "Plans"],
    steps: [
      "Open Settings, then Plan & Billing.",
      "Compare Free, Plus, Unlimited, Dealer Pro, and Dedicated.",
      "Upgrade there, or manage an existing subscription in the billing portal.",
    ],
    image: "/help/plans-billing.png",
    alt: "Plan and billing settings with the current plan",
  },
  {
    slug: "albums",
    title: "Build Albums",
    summary: "Group items into a set and see how complete it is.",
    group: "Sets",
    headings: ["Albums"],
    steps: [
      "Open Albums.",
      "Create a set and add items from the vault.",
      "The set score updates as you fill slots.",
    ],
    image: "/help/albums.png",
    alt: "Albums page ready to create a set from a template",
  },
  {
    slug: "want-list",
    title: "Keep a Want-List",
    summary: "Track pieces you still want and what you would trade.",
    group: "Sets",
    headings: ["Want-List"],
    steps: [
      "Open Want-List.",
      "Add the coin, note, or card you are looking for.",
      "Mark pieces you would trade when you are ready to deal.",
    ],
    image: "/help/want-list.png",
    alt: "Want-List form with a sample target and an empty list",
  },
  {
    slug: "alerts",
    title: "Set Alerts",
    summary: "Get a note when spot or the gold/silver ratio crosses a line you set.",
    group: "Market",
    headings: ["Alerts"],
    steps: [
      "Open Alerts.",
      "Choose a metal or the gold/silver ratio and the price that should notify you.",
      "Turn the alert off when you no longer need it.",
    ],
    image: "/help/alerts.png",
    alt: "Price Alerts form for a silver spot rule, with no rules saved",
  },
  {
    slug: "deal-finder",
    title: "Use Deal Finder",
    summary: "Look for bullion priced near melt and shops that match your list.",
    group: "Market",
    headings: ["Deal Finder"],
    steps: [
      "Open Deal Finder.",
      "Review listings next to melt.",
      "Open a shop or a quote when you want to follow up.",
    ],
    image: "/help/deal-finder.png",
    alt: "Deal Finder set to 1 oz American Silver Eagle with no fresh offers",
  },
  {
    slug: "submissions",
    title: "Send grading Submissions",
    summary: "Track a batch you sent to a grading service.",
    group: "Grading",
    headings: ["Submissions"],
    steps: [
      "Open Submissions.",
      "Start a batch and add the raw items you are sending.",
      "Update the status when the service receives them and when they come back.",
    ],
    image: "/help/submissions.png",
    alt: "Grading Submissions form for a new PCGS batch",
  },
  {
    slug: "group-grading",
    title: "Split a Group Grading batch",
    summary: "Share one submission with other collectors and split the fee.",
    group: "Grading",
    headings: ["Group Grading"],
    steps: [
      "Open Group Grading.",
      "Create a hub and invite the other collectors.",
      "Each person sees their own items. The fee split stays on the hub.",
    ],
    image: "/help/group-grading.png",
    alt: "Group Grading hub with host and invite forms",
  },
  {
    slug: "verify-lab",
    title: "Use the Verify Lab",
    summary: "Check a piece with the lab tools before you rely on a listing.",
    group: "Grading",
    headings: ["Verify Lab"],
    steps: [
      "Open Verify Lab.",
      "Follow the check for the kind of piece you have.",
      "Keep the result with the item if you want a record.",
    ],
    image: "/help/verify-lab.png",
    alt: "Verification Lab ready to select a vault item",
  },
  {
    slug: "tax-center",
    title: "Use the Tax Center",
    summary: "See gains and losses and export a Form 8949 style report.",
    group: "Tax & Estate",
    headings: ["Tax Center"],
    steps: [
      "Open Tax Center.",
      "Choose the year and the lot method you use.",
      "Export the report for your records. This is not tax advice.",
    ],
    image: "/help/tax-center.png",
    alt: "Tax Center with a year summary and export",
  },
  {
    slug: "insurance",
    title: "Build an Insurance packet",
    summary: "Make a packet of photos and values for an insurer or an estate file.",
    group: "Tax & Estate",
    headings: ["Insurance"],
    steps: [
      "Open Insurance.",
      "Choose the items to include.",
      "Download the packet. Check the values before you send it.",
    ],
    image: "/help/insurance.png",
    alt: "Insurance page ready to build a packet",
  },
  {
    slug: "emergency",
    title: "Set up Emergency access",
    summary: "Leave a trusted person a way in if you cannot open the vault.",
    group: "Tax & Estate",
    headings: ["Emergency"],
    steps: [
      "Open Emergency.",
      "Name the person and how they should get access.",
      "Store the tag or the instructions somewhere they can find, not only in the app.",
    ],
    image: "/help/emergency.png",
    alt: "Emergency access setup for a trusted person",
  },
  {
    slug: "dealer-desk",
    title: "Work the Dealer Desk",
    summary: "Write a buy ticket, a consignment, or a memo on Dealer Pro.",
    group: "Dealer",
    headings: ["Dealer Desk"],
    steps: [
      "Open Dealer Desk. The plan has to include Dealer Pro.",
      "Start a buy ticket or a consignment and add the pieces.",
      "Save the ticket so the desk and the vault stay in step.",
    ],
    image: "/help/dealer-desk.png",
    alt: "Dealer Desk explaining that Dealer Pro is required",
  },
  {
    slug: "pos",
    title: "Ring a sale in POS",
    summary: "Sell from the counter and print a receipt.",
    group: "Dealer",
    headings: ["POS"],
    steps: [
      "Open POS.",
      "Add items, apply the tax rules for your shop, and take payment.",
      "Print or share the receipt. The sold item updates in the vault.",
    ],
    image: "/help/pos.png",
    alt: "Point of sale screen explaining that Dealer Pro is required",
  },
  {
    slug: "settings",
    title: "Change Settings and BYOK keys",
    summary: "Update your profile, plan, and the keys the vault uses.",
    group: "Account",
    headings: ["Settings"],
    steps: [
      "Open Settings.",
      "Profile holds your name and password. Plan & Billing holds the subscription.",
      "Add a provider key in the keys section. The page shows a hint, not the full key.",
    ],
    image: "/help/settings.png",
    alt: "Settings opened on Plan and Billing for the free Collector Vault",
  },
  {
    slug: "privacy-showcase",
    title: "Hide values and share a showcase",
    summary: "Blur prices at a show, or publish a link that leaves the prices off.",
    group: "Account",
    headings: ["Privacy blur", "Showcase"],
    steps: [
      "Turn on privacy blur from the app shell when you are at a table.",
      "Create a public showcase when you want a link other people can open.",
      "The public link does not show cost or the private notes.",
    ],
    image: "/help/privacy-showcase.png",
    alt: "Dashboard with Privacy on, hiding the vault totals",
  },
  {
    slug: "self-host",
    title: "Self-host Stacker Stash",
    summary: "Run your own copy. Cluster hostnames stay in the private runbooks.",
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
      "Customers change their own plan under Settings, Plan & Billing.",
      "Operators reconcile the store webhooks listed in the billing checklist in the repository.",
      "Never paste a live card number or a secret key into this help page.",
    ],
    image: "/help/billing-operations.png",
    alt: "Plan and billing settings for the free Collector Vault, with no card shown",
  },
  {
    slug: "api",
    title: "Read the API",
    summary: "The HTTP API is documented at the OpenAPI page. Do not paste keys into help.",
    group: "Operators",
    headings: ["API"],
    steps: [
      "Signed-in developers open the API docs at /api/v1/docs.",
      "Send the workspace id header the docs describe.",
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
    headings: ["Weight", "Goldbacks", "Silverbacks"],
    steps: [
      "Open the vault. A metal item shows its entered weight and fine troy ounces.",
      "Goldbacks and Silverbacks are paper with metal, so they keep a weight. A fiat note does not.",
      "A priced metal with no fine weight is marked melt incomplete instead of adding $0.00.",
    ],
    image: "/help/vault.png",
    alt: "Vault collection list with search and category filters",
  },
  {
    slug: "vault-reports",
    title: "Vault reports",
    summary: "Compare what you paid with the live market and track Collection Completeness across sets.",
    group: "Tax & Estate",
    headings: ["Reports", "Sell", "Completeness"],
    steps: [
      "Open Reports. Every signed-in member can read them.",
      "The sell comparison ranks weighted items that have a purchase price against the liquidation bid and the retail market.",
      "Collection Completeness tracks owned vs. missing coins across US Mint and world series checklists.",
      "Use the links on that page for the tax export and the insurance packet. Those exports are unchanged.",
    ],
    image: "/help/dashboard.png",
    alt: "Dashboard with live spot prices and vault totals",
  },
  {
    slug: "install-pwa",
    title: "Install the web app (PWA)",
    summary: "Add Stacker Stash to your iPhone, Android, or desktop home screen for offline coin-show mode.",
    group: "Start",
    headings: ["Install", "PWA", "iPhone"],
    steps: [
      "Open the Install App button in the header, footer, or Settings (or in the mobile More sheet).",
      "On iPhone Safari, tap Share and then Add to Home Screen; on desktop Chrome or Edge, accept the browser install prompt.",
      "Viewed items, valuations, and photos stay cached for low-signal coin shows.",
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
    const haystack = [article.title, article.summary, ...article.headings, ...article.steps]
      .join("\n")
      .toLowerCase();
    return haystack.includes(needle);
  });
}
