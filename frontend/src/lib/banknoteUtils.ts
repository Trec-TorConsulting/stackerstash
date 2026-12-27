export const GOLDBACK_DENOMINATIONS = [
  { denom: "1/4", weightOzt: 0.00025, grams: 0.00778 },
  { denom: "1/2", weightOzt: 0.0005, grams: 0.01555 },
  { denom: "1", weightOzt: 0.001, grams: 0.0311 },
  { denom: "2", weightOzt: 0.002, grams: 0.06221 },
  { denom: "5", weightOzt: 0.005, grams: 0.15552 },
  { denom: "10", weightOzt: 0.01, grams: 0.31103 },
  { denom: "25", weightOzt: 0.025, grams: 0.77759 },
  { denom: "50", weightOzt: 0.05, grams: 1.55517 },
  { denom: "100", weightOzt: 0.1, grams: 3.11035 },
] as const;

export const GOLDBACK_STATES = [
  "Utah",
  "Nevada",
  "New Hampshire",
  "Wyoming",
  "South Dakota",
  "Florida",
  "Oklahoma",
  "Arizona",
  "Idaho",
  "California",
  "Washington D.C.",
  "Texas",
] as const;

export const FRB_DISTRICT_MAP: Record<string, { code: string; bank: string }> = {
  A: { code: "A1", bank: "Boston" },
  B: { code: "B2", bank: "New York" },
  C: { code: "C3", bank: "Philadelphia" },
  D: { code: "D4", bank: "Cleveland" },
  E: { code: "E5", bank: "Richmond" },
  F: { code: "F6", bank: "Atlanta" },
  G: { code: "G7", bank: "Chicago" },
  H: { code: "H8", bank: "St. Louis" },
  I: { code: "I9", bank: "Minneapolis" },
  J: { code: "J10", bank: "Kansas City" },
  K: { code: "K11", bank: "Dallas" },
  L: { code: "L12", bank: "San Francisco" },
};

export function decodeFrbDistrict(serialOrCode: string): { code: string; bank: string } | null {
  const cleaned = (serialOrCode || "").trim().toUpperCase();
  if (!cleaned) return null;
  const letterMatch = cleaned.match(/^[A-L]$/);
  if (letterMatch) return FRB_DISTRICT_MAP[letterMatch[0]] || null;
  const codeMatch = cleaned.match(/^([A-L])(?:1[0-2]|[1-9])\b/);
  if (codeMatch) return FRB_DISTRICT_MAP[codeMatch[1]] || null;
  const modernMatch = cleaned.match(/^[A-Z]([A-L])\d{6,}/);
  if (modernMatch) return FRB_DISTRICT_MAP[modernMatch[1]] || null;
  const leadMatch = cleaned.match(/^([A-L])\d{6,}/);
  if (leadMatch) return FRB_DISTRICT_MAP[leadMatch[1]] || null;
  return null;
}

export function getGoldbackWeightOzt(denom: string): number | null {
  const found = GOLDBACK_DENOMINATIONS.find((d) => d.denom === denom.trim());
  return found ? found.weightOzt : null;
}
