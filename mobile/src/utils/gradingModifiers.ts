import eligibilityJson from '../data/designation_eligibility.json';
import photogradeJson from '../data/photograde_plates.json';

export interface PhotogradeMilestoneMeta {
  code: string;
  numeric: number;
  label: string;
  wear_level: number;
}

export interface PhotogradeHighPoint {
  id: string;
  label: string;
  cx: number;
  cy: number;
  r: number;
}

export interface PhotogradeMilestoneDetail {
  obverse_note: string;
  reverse_note: string;
  cc0_photo_url: string | null;
  license: string | null;
  attribution: string | null;
}

export interface PhotogradeSeriesPlate {
  series_id: string;
  name: string;
  aliases: string[];
  metal_tone: string;
  obverse_high_points: PhotogradeHighPoint[];
  reverse_high_points: PhotogradeHighPoint[];
  milestones: Record<string, PhotogradeMilestoneDetail>;
}

export interface DesignationRule {
  label: string;
  eligible_series_label: string;
  series_patterns: string[];
  exclude_series_patterns?: string[];
  proof_only?: boolean;
}

export interface LabeledOption {
  code: string;
  label: string;
}

export const PHOTOGRADE_MILESTONES: PhotogradeMilestoneMeta[] = photogradeJson.milestones;
export const PHOTOGRADE_SERIES: PhotogradeSeriesPlate[] =
  photogradeJson.series as PhotogradeSeriesPlate[];
export const PHOTOGRADE_LICENSE: string = photogradeJson.license;

export const STRIKE_DESIGNATION_RULES = eligibilityJson.strike as Record<string, DesignationRule>;
export const COLOR_DESIGNATION_RULES = eligibilityJson.color as Record<string, DesignationRule>;
export const SURFACE_PROBLEM_OPTIONS: LabeledOption[] = eligibilityJson.surface_problems;
export const CAC_STICKER_OPTIONS: LabeledOption[] = eligibilityJson.cac_stickers;
export const EYE_APPEAL_OPTIONS: LabeledOption[] = eligibilityJson.eye_appeal_tiers;
export const SLAB_GENERATION_OPTIONS: LabeledOption[] = eligibilityJson.slab_generations;

export function findPhotogradeSeries(series?: string, title?: string): PhotogradeSeriesPlate | null {
  const haystack = `${series || ''} ${title || ''}`.trim().toLowerCase();
  if (!haystack) return null;
  for (const entry of PHOTOGRADE_SERIES) {
    if (
      haystack.includes(entry.series_id.replace(/_/g, ' ')) ||
      haystack.includes(entry.name.toLowerCase()) ||
      entry.aliases.some((alias) => haystack.includes(alias.toLowerCase()))
    ) {
      return entry;
    }
  }
  return null;
}

function matchesSeriesPattern(pattern: string, haystack: string): boolean {
  const p = (pattern || '').trim().toLowerCase();
  if (!p) return false;
  const escaped = p.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
  return new RegExp(`(?<![a-z0-9])${escaped}(?![a-z0-9])`).test(haystack);
}

function ruleMatchesSeries(rule: DesignationRule, haystack: string): boolean {
  const excludes = rule.exclude_series_patterns ?? [];
  if (excludes.length > 0 && excludes.some((p) => matchesSeriesPattern(p, haystack))) {
    return false;
  }
  const patterns = rule.series_patterns ?? [];
  if (patterns.length === 0) return true;
  return patterns.some((p) => matchesSeriesPattern(p, haystack));
}

export function getEligibleDesignations(
  series?: string,
  title?: string,
  grade?: string,
): { strike: LabeledOption[]; color: LabeledOption[] } {
  const haystack = `${series || ''} ${title || ''}`.trim().toLowerCase();
  const isProof = /\b(?:pf|pr|proof)[-\s]*\d*\b/i.test(grade || '') || haystack.includes('proof');
  const hasHint = Boolean(haystack);

  const strike: LabeledOption[] = [{ code: 'NONE', label: 'None' }];
  for (const [code, rule] of Object.entries(STRIKE_DESIGNATION_RULES)) {
    if (rule.proof_only) {
      if (isProof || !grade) strike.push({ code, label: rule.label });
      continue;
    }
    if (!hasHint || ruleMatchesSeries(rule, haystack)) {
      strike.push({ code, label: rule.label });
    }
  }

  const color: LabeledOption[] = [{ code: 'NONE', label: 'None' }];
  for (const [code, rule] of Object.entries(COLOR_DESIGNATION_RULES)) {
    if (!hasHint || ruleMatchesSeries(rule, haystack)) {
      color.push({ code, label: rule.label });
    }
  }

  return { strike, color };
}
