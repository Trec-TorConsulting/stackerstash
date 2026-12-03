/** Offline acoustic ping profiles and alloy specific-gravity catalog. */

export type CoinPingProfile = {
  code: string;
  label: string;
  alloy: "Ag999" | "Ag9999" | "Au999" | "Au9999" | "Au916" | "CuNi" | "Ag900" | "other";
  targetHz: number;
  toleranceHz: number;
  weightG: number;
  diameterMm: number;
  thicknessMm: number;
};

export const ALLOY_SG: Record<string, number> = {
  Ag999: 10.49,
  Ag9999: 10.5,
  Au999: 19.3,
  Au9999: 19.32,
  Au916: 17.45,
  Ag900: 10.34,
  CuNi: 8.9,
};

export const COIN_PING_PROFILES: CoinPingProfile[] = [
  { code: "ASE", label: "American Silver Eagle", alloy: "Ag999", targetHz: 4120, toleranceHz: 80, weightG: 31.103, diameterMm: 40.6, thicknessMm: 2.98 },
  { code: "AGE", label: "American Gold Eagle (1 oz)", alloy: "Au916", targetHz: 3850, toleranceHz: 90, weightG: 33.931, diameterMm: 32.7, thicknessMm: 2.87 },
  { code: "BUFFALO", label: "American Buffalo (1 oz)", alloy: "Au9999", targetHz: 3920, toleranceHz: 85, weightG: 31.103, diameterMm: 32.7, thicknessMm: 2.95 },
  { code: "MAPLE_AG", label: "Silver Maple Leaf", alloy: "Ag9999", targetHz: 4180, toleranceHz: 80, weightG: 31.103, diameterMm: 38.0, thicknessMm: 3.29 },
  { code: "KRUGERRAND", label: "Krugerrand (1 oz)", alloy: "Au916", targetHz: 3780, toleranceHz: 90, weightG: 33.93, diameterMm: 32.77, thicknessMm: 2.84 },
  { code: "MORGAN", label: "Morgan / Peace Dollar", alloy: "Ag900", targetHz: 3650, toleranceHz: 100, weightG: 26.73, diameterMm: 38.1, thicknessMm: 2.4 },
  { code: "HALF_90", label: "90% Half Dollar", alloy: "Ag900", targetHz: 4520, toleranceHz: 120, weightG: 12.5, diameterMm: 30.6, thicknessMm: 2.15 },
  { code: "QUARTER_90", label: "90% Quarter", alloy: "Ag900", targetHz: 5100, toleranceHz: 140, weightG: 6.25, diameterMm: 24.3, thicknessMm: 1.75 },
  { code: "SOVEREIGN", label: "British Sovereign", alloy: "Au916", targetHz: 6200, toleranceHz: 150, weightG: 7.988, diameterMm: 22.05, thicknessMm: 1.52 },
  { code: "PANDA", label: "Chinese Panda (1 oz Ag)", alloy: "Ag999", targetHz: 4050, toleranceHz: 90, weightG: 31.103, diameterMm: 40.0, thicknessMm: 2.98 },
];

export function matchResonance(
  peaksHz: number[],
  profile: CoinPingProfile
): { matched: boolean; nearestHz: number | null; deltaHz: number | null } {
  if (!peaksHz.length) return { matched: false, nearestHz: null, deltaHz: null };
  let nearest = peaksHz[0];
  let best = Math.abs(peaksHz[0] - profile.targetHz);
  for (const hz of peaksHz) {
    const d = Math.abs(hz - profile.targetHz);
    if (d < best) {
      best = d;
      nearest = hz;
    }
  }
  return {
    matched: best <= profile.toleranceHz,
    nearestHz: nearest,
    deltaHz: best,
  };
}

export type DimensionalCheck = {
  weightOk: boolean;
  diameterOk: boolean;
  thicknessOk: boolean;
  sgOk: boolean;
  expectedSg: number;
  measuredSg: number | null;
  allOk: boolean;
};

export function checkDimensions(
  profile: CoinPingProfile,
  measured: {
    weightG?: number | null;
    diameterMm?: number | null;
    thicknessMm?: number | null;
    dryG?: number | null;
    wetG?: number | null;
  },
  tolerances = { weightPct: 0.02, diameterMm: 0.15, thicknessMm: 0.12, sgPct: 0.02 }
): DimensionalCheck {
  const expectedSg = ALLOY_SG[profile.alloy] ?? 0;
  let measuredSg: number | null = null;
  if (measured.dryG != null && measured.wetG != null && measured.dryG > measured.wetG) {
    measuredSg = measured.dryG / (measured.dryG - measured.wetG);
  }

  const weightOk =
    measured.weightG == null
      ? true
      : Math.abs(measured.weightG - profile.weightG) / profile.weightG <= tolerances.weightPct;
  const diameterOk =
    measured.diameterMm == null
      ? true
      : Math.abs(measured.diameterMm - profile.diameterMm) <= tolerances.diameterMm;
  const thicknessOk =
    measured.thicknessMm == null
      ? true
      : Math.abs(measured.thicknessMm - profile.thicknessMm) <= tolerances.thicknessMm;
  const sgOk =
    measuredSg == null || expectedSg === 0
      ? true
      : Math.abs(measuredSg - expectedSg) / expectedSg <= tolerances.sgPct;

  return {
    weightOk,
    diameterOk,
    thicknessOk,
    sgOk,
    expectedSg,
    measuredSg,
    allOk: weightOk && diameterOk && thicknessOk && sgOk,
  };
}
