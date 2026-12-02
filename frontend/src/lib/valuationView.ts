/**
 * Display-currency, valuation-mode (Retail vs Liquidation Bid), and constitutional/junk silver helpers.
 * Canonical values stay USD on the backend; the dashboard converts at read time via API params.
 */

export const SUPPORTED_CURRENCIES = [
  "USD",
  "CAD",
  "EUR",
  "GBP",
  "AUD",
  "CHF",
  "JPY",
  "SGD",
  "MXN",
  "NZD",
  "HKD",
  "NOK",
  "SEK",
  "INR",
  "ZAR",
] as const;

export type DisplayCurrency = (typeof SUPPORTED_CURRENCIES)[number];
export type ValuationMode = "RETAIL" | "LIQUIDATION";

export const VALUATION_MODE_LABELS: Record<ValuationMode, string> = {
  RETAIL: "Retail",
  LIQUIDATION: "Liquidation Bid",
};

export interface ValuationViewPrefs {
  currency: DisplayCurrency;
  mode: ValuationMode;
}

export const DEFAULT_VALUATION_VIEW: ValuationViewPrefs = { currency: "USD", mode: "RETAIL" };

const VIEW_KEY_PREFIX = "stackerstash.valuationView.";

export function isSupportedCurrency(value: unknown): value is DisplayCurrency {
  return typeof value === "string" && (SUPPORTED_CURRENCIES as readonly string[]).includes(value);
}

/** Load the per-vault valuation view preference (falls back to USD / Retail). */
export function loadValuationView(workspaceId: string): ValuationViewPrefs {
  try {
    const raw = localStorage.getItem(`${VIEW_KEY_PREFIX}${workspaceId}`);
    if (!raw) return { ...DEFAULT_VALUATION_VIEW };
    const parsed = JSON.parse(raw) as Partial<ValuationViewPrefs>;
    return {
      currency: isSupportedCurrency(parsed.currency) ? parsed.currency : "USD",
      mode: parsed.mode === "LIQUIDATION" ? "LIQUIDATION" : "RETAIL",
    };
  } catch {
    return { ...DEFAULT_VALUATION_VIEW };
  }
}

export function saveValuationView(workspaceId: string, prefs: ValuationViewPrefs): void {
  try {
    localStorage.setItem(`${VIEW_KEY_PREFIX}${workspaceId}`, JSON.stringify(prefs));
  } catch {
    // storage unavailable (private mode / quota) — preference simply won't persist
  }
}

export function formatMoney(
  value: string | number | null | undefined,
  currency: string = "USD"
): string {
  if (value === null || value === undefined || value === "") return "—";
  const num = typeof value === "string" ? Number(value) : value;
  if (Number.isNaN(num)) return "—";
  const digits = currency === "JPY" ? 0 : 2;
  try {
    return new Intl.NumberFormat("en-US", {
      style: "currency",
      currency,
      minimumFractionDigits: digits,
      maximumFractionDigits: digits,
    }).format(num);
  } catch {
    return `${num.toFixed(digits)} ${currency}`;
  }
}

// ---------------------------------------------------------------------------
// Constitutional / junk silver (fine troy ounces per $1.00 face value).
// Mirrors backend apps/valuation/valuation_math.py so preview and persistence match.
// ---------------------------------------------------------------------------

export interface ConstitutionalSilverPreset {
  key: string;
  label: string;
  /** Fine troy ounces of silver per $1 face value. */
  ozPerDollar: number;
  purity: string;
  country: string;
  title: string;
}

export const CONSTITUTIONAL_SILVER_PRESETS: ConstitutionalSilverPreset[] = [
  {
    key: "US_90_CIRC",
    label: "US 90% Circulated",
    ozPerDollar: 0.715,
    purity: "0.900000",
    country: "United States",
    title: "90% Silver Constitutional Coins (Circulated)",
  },
  {
    key: "US_90_UNC",
    label: "US 90% Uncirculated",
    ozPerDollar: 0.7234,
    purity: "0.900000",
    country: "United States",
    title: "90% Silver Constitutional Coins (Uncirculated)",
  },
  {
    key: "US_40_KENNEDY",
    label: "US 40% Kennedy Half Dollars",
    ozPerDollar: 0.295,
    purity: "0.400000",
    country: "United States",
    title: "40% Silver Kennedy Half Dollars",
  },
  {
    key: "US_35_WAR_NICKEL",
    label: "US 35% War Nickels",
    ozPerDollar: 0.05626,
    purity: "0.350000",
    country: "United States",
    title: "35% Silver War Nickels",
  },
  {
    key: "CA_80_SILVER",
    label: "Canadian 80% Silver",
    ozPerDollar: 0.6,
    purity: "0.800000",
    country: "Canada",
    title: "80% Silver Canadian Coins",
  },
];

export function findConstitutionalPreset(key: string): ConstitutionalSilverPreset | undefined {
  return CONSTITUTIONAL_SILVER_PRESETS.find((p) => p.key === key);
}

export interface JunkSilverResult {
  faceValue: number;
  fineTroyOz: number;
  /** Melt multiple of face value ("X × Face") at the supplied spot, or null without a spot. */
  xFace: number | null;
  /** Melt value in USD at the supplied spot, or null without a spot. */
  meltValueUsd: number | null;
}

function round(value: number, places: number): number {
  const f = 10 ** places;
  return Math.round((value + Number.EPSILON) * f) / f;
}

/** Calculate fine ozt, `X × Face`, and melt for a face value of the given preset. */
export function calculateJunkSilver(
  faceValue: number,
  presetKey: string,
  silverSpotUsd?: number | null
): JunkSilverResult {
  const preset = findConstitutionalPreset(presetKey);
  const fv = Number.isFinite(faceValue) && faceValue > 0 ? faceValue : 0;
  if (!preset) {
    return { faceValue: fv, fineTroyOz: 0, xFace: null, meltValueUsd: null };
  }
  const fineTroyOz = round(fv * preset.ozPerDollar, 4);
  const hasSpot = typeof silverSpotUsd === "number" && silverSpotUsd > 0;
  return {
    faceValue: fv,
    fineTroyOz,
    xFace: hasSpot ? round(silverSpotUsd * preset.ozPerDollar, 2) : null,
    meltValueUsd: hasSpot ? round(fineTroyOz * silverSpotUsd, 2) : null,
  };
}

/** Intake form state pre-filled from a junk silver calculation (consumed by ScanAddPage). */
export interface JunkSilverIntakePreset {
  title: string;
  category: "COIN";
  country: string;
  denomination: string;
  metal_type: "SILVER";
  weight_value: string;
  weight_unit: "OZ_T";
  purity: string;
  quantity: number;
  notes: string;
}

/**
 * Build intake values. The weight is stored as total fine ozt with `purity = 1` so the backend's
 * computed `fine_troy_oz` matches the calculator exactly.
 */
export function buildJunkSilverIntake(
  faceValue: number,
  presetKey: string
): JunkSilverIntakePreset | null {
  const preset = findConstitutionalPreset(presetKey);
  if (!preset || !(faceValue > 0)) return null;
  const { fineTroyOz } = calculateJunkSilver(faceValue, presetKey);
  return {
    title: `${preset.title} — $${faceValue.toFixed(2)} face`,
    category: "COIN",
    country: preset.country,
    denomination: `$${faceValue.toFixed(2)} face`,
    metal_type: "SILVER",
    weight_value: fineTroyOz.toFixed(4),
    weight_unit: "OZ_T",
    purity: "1.000000",
    quantity: 1,
    notes: `Constitutional silver: $${faceValue.toFixed(2)} face × ${preset.ozPerDollar} ozt/$1 = ${fineTroyOz.toFixed(4)} fine ozt.`,
  };
}
