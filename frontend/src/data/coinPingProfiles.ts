/** Canonical multi-mode acoustic ping profiles, dual SG math, and counterfeit diagnostics. */

import canonicalData from "./acousticPingProfiles.json";

export type SgMethod = "TARED_WATER_CUP" | "SUSPENDED_WEIGHT";
export type MagneticResponse =
  | "UNKNOWN"
  | "NON_MAGNETIC"
  | "DIAMAGNETIC_SLIDE"
  | "WEAKLY_MAGNETIC"
  | "STRONGLY_MAGNETIC";

export type CoinPingProfile = {
  code: string;
  key?: string;
  label: string;
  alloy: string;
  targetHz: number | null;
  f1Hz: number | null;
  f2Hz: number | null;
  f3Hz: number | null;
  tolerancePct: number | null;
  toleranceHz: number | null;
  measurementSource: string | null;
  measuredAt: string | null;
  reedSource: string | null;
  weightG: number;
  weightToleranceG: number;
  diameterMm: number;
  thicknessMm: number;
  edgeType?: string;
  reedCount?: number | null;
  sgTarget: number;
  sgTolerance: number;
  magneticResponse: MagneticResponse;
  yearMin?: number;
  yearMax?: number;
  matchKeywords?: string[];
};

export function hasMeasuredAcousticProfile(profile?: CoinPingProfile | null): boolean {
  if (!profile) return false;
  return Boolean(
    profile.measurementSource &&
      profile.measurementSource.trim().length > 0 &&
      profile.f1Hz != null &&
      profile.f1Hz > 0 &&
      profile.tolerancePct != null &&
      profile.tolerancePct > 0
  );
}

export function hasSourcedReedCount(profile?: CoinPingProfile | null): boolean {
  if (!profile) return false;
  return Boolean(
    profile.reedSource &&
      profile.reedSource.trim().length > 0 &&
      profile.reedCount != null
  );
}

export type CounterfeitDiagnosticCard = {
  target: string;
  risk_level: string;
  common_fakes: string[];
  diagnostics: string[];
};

export const ALLOY_SG: Record<string, number> = Object.fromEntries(
  Object.entries(canonicalData.alloy_sg).map(([k, v]) => [k, v.sg])
);

export const COIN_PING_PROFILES: CoinPingProfile[] = canonicalData.profiles.map((row) => {
  const r = row as Record<string, unknown>;
  const f1 = typeof r.f1_hz === "number" ? r.f1_hz : null;
  const f2 = typeof r.f2_hz === "number" ? r.f2_hz : null;
  const f3 = typeof r.f3_hz === "number" ? r.f3_hz : null;
  const tolPct = typeof r.tolerance_pct === "number" ? r.tolerance_pct : null;
  return {
    code: row.code,
    key: row.key,
    label: row.title,
    alloy: row.alloy,
    targetHz: f1,
    f1Hz: f1,
    f2Hz: f2,
    f3Hz: f3,
    tolerancePct: tolPct,
    toleranceHz: f1 != null && tolPct != null ? Math.round((f1 * tolPct) / 100) : null,
    measurementSource: typeof r.measurement_source === "string" ? r.measurement_source : null,
    measuredAt: typeof r.measured_at === "string" ? r.measured_at : null,
    reedSource: typeof r.reed_source === "string" ? r.reed_source : null,
    weightG: row.weight_g,
    weightToleranceG: row.weight_tolerance_g,
    diameterMm: row.diameter_mm,
    thicknessMm: row.thickness_mm,
    edgeType: row.edge_type,
    reedCount: typeof r.reed_count === "number" ? r.reed_count : null,
    sgTarget: row.sg_target,
    sgTolerance: row.sg_tolerance,
    magneticResponse: row.magnetic_response as MagneticResponse,
    yearMin: "year_min" in row ? (row.year_min as number) : undefined,
    yearMax: "year_max" in row ? (row.year_max as number) : undefined,
    matchKeywords: row.match_keywords,
  };
});

export const COUNTERFEIT_DIAGNOSTICS: Array<{
  pattern: RegExp;
  card: CounterfeitDiagnosticCard;
}> = [
  {
    pattern: /\b1909[-\s]?S\s*VDB\b/i,
    card: {
      target: "1909-S VDB Lincoln Cent",
      risk_level: "CRITICAL",
      common_fakes: ["Added 'S' mint mark", "Added 'V.D.B.' initials", "Cast fakes"],
      diagnostics: [
        "Only 4 genuine S-mintmark positions exist; upper serif notch on parallel serifs.",
        "Slanted crossbar on 'B' in V.D.B. on reverse.",
        "Weight must be 3.11 g ± 0.13 g bronze (non-magnetic).",
      ],
    },
  },
  {
    pattern: /\b1914[-\s]?D\b.*\b(?:LINCOLN|CENT|PENNY)\b/i,
    card: {
      target: "1914-D Lincoln Wheat Cent",
      risk_level: "CRITICAL",
      common_fakes: ["Altered 1944-D (removed first 4)", "Added D mint mark on 1914-P"],
      diagnostics: [
        "Genuine 1914-D has NO V.D.B. initials on Lincoln's shoulder truncation.",
        "Compare digit spacing between 1-9 and 9-1 to rule out altered 1944-D.",
      ],
    },
  },
  {
    pattern: /\b1916[-\s]?D\b.*\b(?:MERCURY|DIME)\b/i,
    card: {
      target: "1916-D Mercury Dime",
      risk_level: "CRITICAL",
      common_fakes: ["Embossed mint mark from 1916-P", "Soldered 'D' mint mark"],
      diagnostics: [
        "Only 4 genuine die pairs exist for 1916-D.",
        "Genuine 'D' has a triangular inner opening with rounded corners and sharp serifs.",
      ],
    },
  },
  {
    pattern: /\b1893[-\s]?S\b.*\bMORGAN\b/i,
    card: {
      target: "1893-S Morgan Silver Dollar",
      risk_level: "CRITICAL",
      common_fakes: ["Added 'S' to 1893-P", "Base-metal Asian cast fakes"],
      diagnostics: [
        "Single obverse die: vertical die scratch inside upright of '1' and die chip in 'R' of LIBERTY.",
        "Weight 26.73 g ± 0.259 g, SG 10.31 ± 0.12 (90% silver).",
      ],
    },
  },
  {
    pattern: /\b1932[-\s]?[DS]\b.*\b(?:WASHINGTON|QUARTER)\b/i,
    card: {
      target: "1932-D / 1932-S Washington Quarter",
      risk_level: "CRITICAL",
      common_fakes: ["Added D or S mint mark to 1932-P", "Tooling marks around mint mark"],
      diagnostics: [
        "Inspect mint mark below wreath on reverse at 10x for solder seam or depression.",
        "Weight 6.25 g ± 0.194 g (90% silver).",
      ],
    },
  },
  {
    pattern: /\b1943\b.*\b(?:COPPER|BRONZE)\b.*\bCENT\b/i,
    card: {
      target: "1943 Copper Lincoln Cent",
      risk_level: "GRAIL_ALERT",
      common_fakes: ["Copper-plated 1943 steel cents", "Altered 1948 cents"],
      diagnostics: [
        "Must be completely NON-MAGNETIC (steel cent sticks immediately).",
        "Weight must be ~3.11 g bronze, not 2.70 g steel.",
      ],
    },
  },
  {
    pattern: /\b1955\b.*\b(?:DDO|DOUBLED\s+DIE)\b/i,
    card: {
      target: "1955 Doubled Die Obverse Lincoln Cent",
      risk_level: "CRITICAL",
      common_fakes: ["Cast fakes", "Poor-man's die deterioration sold as DDO"],
      diagnostics: [
        "Dramatic rounded doubling on LIBERTY, IN GOD WE TRUST, and 1955.",
        "Verify vertical die polish lines on reverse T of CENT.",
      ],
    },
  },
  {
    pattern: /\bTRADE\s+DOLLAR\b/i,
    card: {
      target: "US Trade Dollar (1873–1885)",
      risk_level: "HIGH",
      common_fakes: ["Brass/base-metal Asian cast fakes", "Added CC mint mark"],
      diagnostics: [
        "Weight must be 27.22 g ± 0.15 g (.900 fine silver, heavier than Morgan 26.73 g).",
        "Diameter 38.1 mm; non-magnetic.",
      ],
    },
  },
  {
    pattern: /\b(?:QUARTER\s+EAGLE|HALF\s+EAGLE|DOUBLE\s+EAGLE|SAINT[- ]GAUDENS|\$2\.50|\$5\s+GOLD|\$10\s+GOLD|\$20\s+GOLD)\b/i,
    card: {
      target: "Pre-1933 US Gold Coinage",
      risk_level: "HIGH",
      common_fakes: ["Jewelry restrikes", "Tungsten-core plated $20 Double Eagles"],
      diagnostics: [
        "Verify exact weight ($2.50=4.18g, $5=8.359g, $10=16.718g, $20=33.436g).",
        "SG target ~17.18 ± 0.15 (90% gold); check edge reeding sharpness.",
      ],
    },
  },
];

export function getCounterfeitDiagnosticForItem(item: {
  title?: string;
  series?: string;
  year?: string | number | null;
  mint_mark?: string;
}): CounterfeitDiagnosticCard | null {
  const blob = `${item.year || ""} ${item.mint_mark || ""} ${item.series || ""} ${item.title || ""}`.trim();
  if (!blob) return null;
  for (const entry of COUNTERFEIT_DIAGNOSTICS) {
    if (entry.pattern.test(blob)) return entry.card;
  }
  return null;
}

export function buildProfileFromItem(item?: {
  title?: string;
  series?: string;
  year?: string | number | null;
  metal_type?: string;
  gross_weight_grams?: string | number | null;
  diameter_mm?: string | number | null;
  thickness_mm?: string | number | null;
  edge_type?: string;
  weight_tolerance_g?: string | number | null;
  specific_gravity_target?: string | number | null;
  ping_frequency_hz_target?: string | number | null;
}): CoinPingProfile | null {
  if (!item) return null;
  const blob = `${item.series || ""} ${item.title || ""}`.toUpperCase();
  const yearMatch = /\b(1[7-9]\d{2}|20[0-2]\d)\b/.exec(`${item.year || ""} ${blob}`);
  const yearNum = yearMatch ? Number(yearMatch[1]) : null;

  if (blob.includes("PANDA") && !blob.includes("GOLD")) {
    const code = yearNum != null && yearNum >= 2016 ? "PANDA_2016_PLUS" : "PANDA_PRE2016";
    return COIN_PING_PROFILES.find((p) => p.code === code) || null;
  }
  const matched = COIN_PING_PROFILES.find((p) => {
    if (p.code.startsWith("PANDA")) return false;
    if (p.code === "BUFFALO" && blob.includes("NICKEL")) return false;
    return (p.matchKeywords || []).some((kw) => blob.includes(kw));
  });
  if (matched) return matched;

  const w = Number(item.gross_weight_grams || 0);
  const d = Number(item.diameter_mm || 0);
  const t = Number(item.thickness_mm || 0);
  const sg = Number(item.specific_gravity_target || 0);
  if (w > 0 || d > 0 || sg > 0) {
    return {
      code: "ITEM_CATALOG",
      label: item.title || "Item Catalog Specs",
      alloy: item.metal_type || "other",
      targetHz: null,
      f1Hz: null,
      f2Hz: null,
      f3Hz: null,
      tolerancePct: null,
      toleranceHz: null,
      measurementSource: null,
      measuredAt: null,
      reedSource: null,
      weightG: w || 0,
      weightToleranceG: Number(item.weight_tolerance_g || 0) || (w > 0 ? Number((w * 0.02).toFixed(4)) : 0),
      diameterMm: d || 0,
      thicknessMm: t || 0,
      edgeType: item.edge_type,
      reedCount: null,
      sgTarget: sg || 0,
      sgTolerance: 0.15,
      magneticResponse:
        item.metal_type === "SILVER"
          ? "DIAMAGNETIC_SLIDE"
          : item.metal_type === "GOLD"
            ? "NON_MAGNETIC"
            : "UNKNOWN",
    };
  }
  return null;
}

export function matchResonance(
  peaksHz: number[],
  profile: CoinPingProfile
): { matched: boolean; nearestHz: number | null; deltaHz: number | null } {
  if (
    !peaksHz.length ||
    !hasMeasuredAcousticProfile(profile) ||
    profile.targetHz == null ||
    profile.toleranceHz == null
  ) {
    return { matched: false, nearestHz: null, deltaHz: null };
  }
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

export function computeSpecificGravity(
  dryG: number,
  wetG: number,
  method: SgMethod = "TARED_WATER_CUP"
): number | null {
  if (!Number.isFinite(dryG) || !Number.isFinite(wetG) || dryG <= 0) return null;
  if (method === "TARED_WATER_CUP") {
    return wetG > 0 ? dryG / wetG : null;
  }
  const denom = dryG - wetG;
  return denom > 0 ? dryG / denom : null;
}

export type DimensionalCheck = {
  weightOk: boolean;
  weightStatus: "PASSED" | "WARNING" | "FAILED";
  diameterOk: boolean;
  thicknessOk: boolean;
  sgOk: boolean;
  magneticOk: boolean;
  reedOk: boolean;
  expectedSg: number;
  measuredSg: number | null;
  overallStatus: "PASSED" | "WARNING" | "FAILED" | "INCONCLUSIVE";
  allOk: boolean;
  hint: string | null;
};

export function checkDimensions(
  profile: CoinPingProfile,
  measured: {
    weightG?: number | null;
    diameterMm?: number | null;
    thicknessMm?: number | null;
    dryG?: number | null;
    wetG?: number | null;
    sgMethod?: SgMethod;
    magneticResponse?: MagneticResponse;
    reedCount?: number | null;
  },
  tolerances = { weightPct: 0.02, diameterMm: 0.15, thicknessMm: 0.12, sgTol: 0 }
): DimensionalCheck {
  const expectedSg = profile.sgTarget || ALLOY_SG[profile.alloy] || 0;
  const sgTol = tolerances.sgTol || profile.sgTolerance || 0.15;
  const sgMethod = measured.sgMethod ?? "TARED_WATER_CUP";
  let measuredSg: number | null = null;
  if (measured.dryG != null && measured.wetG != null) {
    measuredSg = computeSpecificGravity(measured.dryG, measured.wetG, sgMethod);
  }

  let evaluatedCount = 0;

  let weightStatus: "PASSED" | "WARNING" | "FAILED" = "PASSED";
  if (measured.weightG != null && profile.weightG > 0) {
    evaluatedCount += 1;
    const wtTol = profile.weightToleranceG || profile.weightG * tolerances.weightPct;
    const diff = Math.abs(measured.weightG - profile.weightG);
    if (diff > wtTol * 1.5) weightStatus = "FAILED";
    else if (diff > wtTol) weightStatus = "WARNING";
  }
  const weightOk = weightStatus === "PASSED";

  const diameterEvaluated = measured.diameterMm != null && profile.diameterMm > 0;
  if (diameterEvaluated) evaluatedCount += 1;
  const diameterOk = !diameterEvaluated
    ? true
    : Math.abs(measured.diameterMm! - profile.diameterMm) <= tolerances.diameterMm;

  const thicknessEvaluated = measured.thicknessMm != null && profile.thicknessMm > 0;
  if (thicknessEvaluated) evaluatedCount += 1;
  const thicknessOk = !thicknessEvaluated
    ? true
    : Math.abs(measured.thicknessMm! - profile.thicknessMm) <= tolerances.thicknessMm;

  const sgEvaluated = measuredSg != null && expectedSg !== 0;
  if (sgEvaluated) evaluatedCount += 1;
  const sgOk = !sgEvaluated ? true : Math.abs(measuredSg! - expectedSg) <= sgTol;

  const mag = measured.magneticResponse || "UNKNOWN";
  const magEvaluated = mag !== "UNKNOWN" && profile.magneticResponse !== "UNKNOWN";
  if (magEvaluated) evaluatedCount += 1;
  const magneticOk = !magEvaluated
    ? true
    : profile.magneticResponse === "STRONGLY_MAGNETIC"
      ? mag === "STRONGLY_MAGNETIC"
      : mag !== "STRONGLY_MAGNETIC";

  const reedScored = hasSourcedReedCount(profile) && measured.reedCount != null;
  if (reedScored) evaluatedCount += 1;
  const reedOk = !reedScored ? true : Number(measured.reedCount) === Number(profile.reedCount);

  let hint: string | null = null;
  if (!magneticOk) {
    hint = "Strongly magnetic response detected on a non-magnetic coin.";
  } else if (!sgOk && measuredSg != null) {
    if (Math.abs(measuredSg - 19.25) <= 0.2 && Math.abs(expectedSg - 17.45) <= 0.3) {
      hint = "SG near 19.25 — possible tungsten-core substitute for 22K gold.";
    } else if (measuredSg < 9.4 && expectedSg >= 10) {
      hint = `SG ${measuredSg.toFixed(2)} matches base metal rather than silver (${expectedSg.toFixed(2)}).`;
    } else {
      hint = `SG ${measuredSg.toFixed(2)} outside ${expectedSg.toFixed(2)} ± ${sgTol.toFixed(2)}.`;
    }
  }

  let overallStatus: "PASSED" | "WARNING" | "FAILED" | "INCONCLUSIVE" = "INCONCLUSIVE";
  if (evaluatedCount > 0) {
    if (weightStatus === "FAILED" || !diameterOk || !thicknessOk || !sgOk || !magneticOk || !reedOk) {
      overallStatus = "FAILED";
    } else if (weightStatus === "WARNING" || mag === "WEAKLY_MAGNETIC") {
      overallStatus = "WARNING";
    } else {
      overallStatus = "PASSED";
    }
  }

  return {
    weightOk,
    weightStatus,
    diameterOk,
    thicknessOk,
    sgOk,
    magneticOk,
    reedOk,
    expectedSg,
    measuredSg,
    overallStatus,
    allOk: overallStatus === "PASSED",
    hint,
  };
}
