import AsyncStorage from '@react-native-async-storage/async-storage';
import canonicalData from '../data/acousticPingProfiles.json';

export type SgMethod = 'TARED_WATER_CUP' | 'SUSPENDED_WEIGHT';
export type MagneticResponse =
  | 'UNKNOWN'
  | 'NON_MAGNETIC'
  | 'DIAMAGNETIC_SLIDE'
  | 'WEAKLY_MAGNETIC'
  | 'STRONGLY_MAGNETIC';

export interface PhysicalProfile {
  code: string;
  key: string;
  title: string;
  alloy: string;
  weight_g: number;
  weight_tolerance_g: number;
  diameter_mm: number;
  thickness_mm: number;
  edge_type: string;
  reed_count: number | null;
  reed_source?: string | null;
  sg_target: number;
  sg_tolerance: number;
  magnetic_response: MagneticResponse;
  f1_hz: number | null;
  f2_hz: number | null;
  f3_hz: number | null;
  tolerance_pct: number | null;
  measurement_source?: string | null;
  measured_at?: string | null;
  match_keywords: string[];
}

export function hasMeasuredAcousticProfile(profile: PhysicalProfile | null | undefined): boolean {
  if (!profile) return false;
  return Boolean(
    profile.measurement_source &&
      profile.measurement_source.trim().length > 0 &&
      profile.f1_hz != null &&
      profile.f1_hz > 0 &&
      profile.tolerance_pct != null &&
      profile.tolerance_pct > 0,
  );
}

export function hasSourcedReedCount(profile: PhysicalProfile | null | undefined): boolean {
  if (!profile) return false;
  return Boolean(
    profile.reed_source &&
      profile.reed_source.trim().length > 0 &&
      profile.reed_count != null,
  );
}

export interface CounterfeitDiagnosticCard {
  target: string;
  risk_level: string;
  common_fakes: string[];
  diagnostics: string[];
}

export let CANONICAL_PROFILES = canonicalData.profiles as PhysicalProfile[];

const CACHED_PROFILES_KEY = 'stackerstash_canonical_verification_profiles_v1';

export function setCanonicalProfiles(profiles: PhysicalProfile[]): void {
  if (Array.isArray(profiles) && profiles.length > 0) {
    CANONICAL_PROFILES = profiles;
  }
}

/**
 * Sync canonical acoustic ping and tolerance profiles from the backend API,
 * caching them in AsyncStorage so bundled JSON serves only as a cold-start seed.
 */
export async function syncPhysicalProfilesFromApi(
  fetcher: () => Promise<{ profiles?: PhysicalProfile[] }>,
): Promise<PhysicalProfile[]> {
  try {
    const res = await fetcher();
    if (Array.isArray(res?.profiles) && res.profiles.length > 0) {
      setCanonicalProfiles(res.profiles);
      await AsyncStorage.setItem(CACHED_PROFILES_KEY, JSON.stringify(res.profiles));
      return CANONICAL_PROFILES;
    }
  } catch {
    // Offline fallback: try cached copy before falling back to bundled seed.
  }
  try {
    const cached = await AsyncStorage.getItem(CACHED_PROFILES_KEY);
    if (cached) {
      const parsed = JSON.parse(cached);
      if (Array.isArray(parsed) && parsed.length > 0) {
        setCanonicalProfiles(parsed as PhysicalProfile[]);
      }
    }
  } catch {
    // Keep bundled cold-start seed.
  }
  return CANONICAL_PROFILES;
}

const COUNTERFEIT_RULES: Array<{ pattern: RegExp; card: CounterfeitDiagnosticCard }> = [
  {
    pattern: /\b1909[-\s]?S\s*VDB\b/i,
    card: {
      target: '1909-S VDB Lincoln Cent',
      risk_level: 'CRITICAL',
      common_fakes: ["Added 'S' mint mark", 'Added V.D.B. initials', 'Cast fakes'],
      diagnostics: [
        'Only 4 genuine S-mintmark positions exist.',
        "Slanted crossbar on 'B' in V.D.B.; 3.11 g ± 0.13 g bronze (non-magnetic).",
      ],
    },
  },
  {
    pattern: /\b1916[-\s]?D\b.*\b(?:MERCURY|DIME)\b/i,
    card: {
      target: '1916-D Mercury Dime',
      risk_level: 'CRITICAL',
      common_fakes: ['Embossed mint mark', "Soldered 'D' mint mark"],
      diagnostics: [
        'Only 4 genuine die pairs exist.',
        "Triangular inner opening on 'D' with rounded corners and sharp serifs.",
      ],
    },
  },
  {
    pattern: /\b1893[-\s]?S\b.*\bMORGAN\b/i,
    card: {
      target: '1893-S Morgan Silver Dollar',
      risk_level: 'CRITICAL',
      common_fakes: ["Added 'S' to 1893-P", 'Base-metal cast fakes'],
      diagnostics: [
        "Diagnostic vertical die scratch inside upright of '1' and die chip in 'R' of LIBERTY.",
        'Weight 26.73 g ± 0.259 g, SG 10.31 ± 0.12.',
      ],
    },
  },
  {
    pattern: /\b1914[-\s]?D\b.*\b(?:LINCOLN|CENT|PENNY)\b/i,
    card: {
      target: '1914-D Lincoln Wheat Cent',
      risk_level: 'CRITICAL',
      common_fakes: ['Altered 1944-D', 'Added D mint mark'],
      diagnostics: ['Genuine 1914-D has NO V.D.B. initials on shoulder truncation.'],
    },
  },
  {
    pattern: /\b1932[-\s]?[DS]\b.*\b(?:WASHINGTON|QUARTER)\b/i,
    card: {
      target: '1932-D / 1932-S Washington Quarter',
      risk_level: 'CRITICAL',
      common_fakes: ['Added D or S mint mark to 1932-P'],
      diagnostics: ['Inspect reverse mint mark at 10x for solder seam; 6.25 g 90% silver.'],
    },
  },
  {
    pattern: /\b1943\b.*\b(?:COPPER|BRONZE)\b.*\bCENT\b/i,
    card: {
      target: '1943 Copper Lincoln Cent',
      risk_level: 'GRAIL_ALERT',
      common_fakes: ['Copper-plated 1943 steel cents'],
      diagnostics: ['Non-magnetic and ~3.11 g (steel cents stick to magnets at ~2.70 g).'],
    },
  },
  {
    pattern: /\bTRADE\s+DOLLAR\b/i,
    card: {
      target: 'US Trade Dollar (1873–1885)',
      risk_level: 'HIGH',
      common_fakes: ['Brass/base-metal Asian cast fakes'],
      diagnostics: ['Weight 27.22 g ± 0.15 g (.900 silver), 38.1 mm, non-magnetic.'],
    },
  },
];

export function getCounterfeitDiagnosticForItem(item: {
  title?: string | null;
  series?: string | null;
  year?: string | number | null;
  mint_mark?: string | null;
}): CounterfeitDiagnosticCard | null {
  const blob = `${item.year || ''} ${item.mint_mark || ''} ${item.series || ''} ${item.title || ''}`.trim();
  if (!blob) return null;
  const hit = COUNTERFEIT_RULES.find((r) => r.pattern.test(blob));
  return hit ? hit.card : null;
}

export function resolveMobilePhysicalProfile(item: {
  title?: string | null;
  series?: string | null;
  year?: string | number | null;
}): PhysicalProfile | null {
  const blob = `${item.series || ''} ${item.title || ''}`.toUpperCase();
  const ym = /\b(1[7-9]\d{2}|20[0-2]\d)\b/.exec(`${item.year || ''} ${blob}`);
  const yr = ym ? Number(ym[1]) : null;
  if (blob.includes('PANDA') && !blob.includes('GOLD')) {
    const targetKey = yr != null && yr >= 2016 ? 'CHINESE_SILVER_PANDA_2016_PLUS' : 'CHINESE_SILVER_PANDA_PRE2016';
    return CANONICAL_PROFILES.find((p) => p.key === targetKey) || null;
  }
  return (
    CANONICAL_PROFILES.find((p) => {
      if (p.key.startsWith('CHINESE_SILVER_PANDA')) return false;
      if (p.code === 'BUFFALO' && blob.includes('NICKEL')) return false;
      return p.match_keywords.some((kw) => blob.includes(kw));
    }) || null
  );
}

export function computeSpecificGravity(
  dryG: number,
  wetG: number,
  method: SgMethod = 'TARED_WATER_CUP'
): number | null {
  if (!Number.isFinite(dryG) || !Number.isFinite(wetG) || dryG <= 0) return null;
  if (method === 'TARED_WATER_CUP') return wetG > 0 ? dryG / wetG : null;
  const denom = dryG - wetG;
  return denom > 0 ? dryG / denom : null;
}

export function evaluatePhysicalChecks(
  profile: PhysicalProfile | null,
  input: {
    weightG?: number | null;
    diameterMm?: number | null;
    thicknessMm?: number | null;
    dryG?: number | null;
    wetG?: number | null;
    sgMethod?: SgMethod;
    magneticResponse?: MagneticResponse;
    reedCount?: number | null;
  }
): {
  overallStatus: 'PASSED' | 'WARNING' | 'FAILED' | 'INCONCLUSIVE';
  measuredSg: number | null;
  message: string;
} {
  const method = input.sgMethod ?? 'TARED_WATER_CUP';
  const measuredSg =
    input.dryG != null && input.wetG != null
      ? computeSpecificGravity(input.dryG, input.wetG, method)
      : null;

  if (!profile) {
    return {
      overallStatus: 'INCONCLUSIVE',
      measuredSg,
      message: measuredSg != null ? `SG ${measuredSg.toFixed(4)} (no catalog target)` : 'No catalog target available',
    };
  }

  let status: 'PASSED' | 'WARNING' | 'FAILED' = 'PASSED';
  let evaluatedCount = 0;
  const notes: string[] = [];

  if (input.weightG != null && profile.weight_g > 0) {
    evaluatedCount += 1;
    const diff = Math.abs(input.weightG - profile.weight_g);
    if (diff > profile.weight_tolerance_g * 1.5) {
      status = 'FAILED';
      notes.push(`Weight ${input.weightG}g out of spec (${profile.weight_g}±${profile.weight_tolerance_g}g)`);
    } else if (diff > profile.weight_tolerance_g) {
      if (status === 'PASSED') status = 'WARNING';
      notes.push('Weight slightly outside mint tolerance (heavy wear?)');
    }
  }
  if (input.diameterMm != null && profile.diameter_mm > 0) {
    evaluatedCount += 1;
    if (Math.abs(input.diameterMm - profile.diameter_mm) > 0.15) {
      status = 'FAILED';
      notes.push(`Diameter ${input.diameterMm}mm vs ${profile.diameter_mm}mm`);
    }
  }
  if (input.thicknessMm != null && profile.thickness_mm > 0) {
    evaluatedCount += 1;
    if (Math.abs(input.thicknessMm - profile.thickness_mm) > 0.12) {
      status = 'FAILED';
      notes.push(`Thickness ${input.thicknessMm}mm vs ${profile.thickness_mm}mm`);
    }
  }
  if (measuredSg != null && profile.sg_target > 0) {
    evaluatedCount += 1;
    if (Math.abs(measuredSg - profile.sg_target) > profile.sg_tolerance) {
      status = 'FAILED';
      notes.push(`SG ${measuredSg.toFixed(3)} vs ${profile.sg_target}±${profile.sg_tolerance}`);
    }
  }
  if (input.reedCount != null && hasSourcedReedCount(profile) && profile.reed_count != null) {
    evaluatedCount += 1;
    if (input.reedCount !== profile.reed_count) {
      status = 'FAILED';
      notes.push(`Reed count ${input.reedCount} vs ${profile.reed_count}`);
    }
  }
  const mag = input.magneticResponse || 'UNKNOWN';
  if (mag !== 'UNKNOWN') {
    evaluatedCount += 1;
    if (profile.magnetic_response === 'STRONGLY_MAGNETIC' && mag !== 'STRONGLY_MAGNETIC') {
      status = 'FAILED';
      notes.push('Expected magnetic steel planchet');
    } else if (profile.magnetic_response !== 'STRONGLY_MAGNETIC' && mag === 'STRONGLY_MAGNETIC') {
      status = 'FAILED';
      notes.push('Counterfeit alert: strongly magnetic response');
    } else if (mag === 'WEAKLY_MAGNETIC' && status === 'PASSED') {
      status = 'WARNING';
      notes.push('Weak magnetic pull — verify with SG/XRF');
    }
  }

  if (evaluatedCount === 0) {
    return {
      overallStatus: 'INCONCLUSIVE',
      measuredSg,
      message: 'Enter one or more measurements to evaluate',
    };
  }

  return {
    overallStatus: status,
    measuredSg,
    message: notes.length ? notes.join(' · ') : 'Within published tolerances',
  };
}

const OFFLINE_VERIF_QUEUE_KEY = 'stackerstash_offline_verification_queue_v1';

export interface QueuedVerification {
  itemId: string;
  body: Record<string, unknown>;
  createdAt: string;
}

export async function enqueueOfflineVerification(
  itemId: string,
  body: Record<string, unknown>
): Promise<QueuedVerification[]> {
  const existing = await listOfflineVerifications();
  const next = [...existing, { itemId, body, createdAt: new Date().toISOString() }];
  await AsyncStorage.setItem(OFFLINE_VERIF_QUEUE_KEY, JSON.stringify(next));
  return next;
}

export async function listOfflineVerifications(): Promise<QueuedVerification[]> {
  const raw = await AsyncStorage.getItem(OFFLINE_VERIF_QUEUE_KEY);
  if (!raw) return [];
  try {
    const parsed = JSON.parse(raw);
    return Array.isArray(parsed) ? parsed : [];
  } catch {
    return [];
  }
}
