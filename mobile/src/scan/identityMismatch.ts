/** Detect and repair contradictions between item title and denomination/series before Add to Vault. */

export interface TitleDenominationMismatch {
  label: string;
  expectedDenomination: string;
  message: string;
}

interface DenomRule {
  label: string;
  expectedDenomination: string;
  titleRe: RegExp;
  matchesDenomRe: RegExp;
  conflictSeriesRe: RegExp;
}

const DENOM_RULES: DenomRule[] = [
  {
    label: 'Half Dollar',
    expectedDenomination: '50 Cents',
    titleRe: /\bhalf\s*dollars?\b|\b50\s*cents?\b/i,
    matchesDenomRe: /\b(?:50\s*c(?:ents?)?|half\s*dollar|0\.50)\b/i,
    conflictSeriesRe: /\b(?:dime|quarter|nickel|cent|penny|innovation\s+dollar|morgan|peace|silver\s+eagle)\b/i,
  },
  {
    label: 'Dime',
    expectedDenomination: '10 Cents',
    titleRe: /\bdimes?\b|\b10\s*cents?\b|\bone\s+dime\b/i,
    matchesDenomRe: /\b(?:10\s*c(?:ents?)?|one\s+dime|dime|0\.10)\b/i,
    conflictSeriesRe: /\b(?:dollar|quarter|nickel|cent|penny)\b/i,
  },
  {
    label: 'Quarter',
    expectedDenomination: '25 Cents',
    titleRe: /\bquarters?\b|\b25\s*cents?\b|\bquarter\s+dollar\b/i,
    matchesDenomRe: /\b(?:25\s*c(?:ents?)?|quarter(?:\s+dollar)?|0\.25)\b/i,
    conflictSeriesRe: /\b(?:dime|half\s*dollar|nickel|cent|penny|innovation\s+dollar)\b/i,
  },
  {
    label: 'Nickel',
    expectedDenomination: '5 Cents',
    titleRe: /\bnickels?\b|\b5\s*cents?\b|\bfive\s+cents?\b/i,
    matchesDenomRe: /\b(?:5\s*c(?:ents?)?|five\s+cents?|nickel|0\.05)\b/i,
    conflictSeriesRe: /\b(?:dime|quarter|half\s*dollar|dollar|cent|penny)\b/i,
  },
  {
    label: 'Cent',
    expectedDenomination: '1 Cent',
    titleRe: /\b(?:cent|cents|penny|pennies)\b|\b1\s*cent\b/i,
    matchesDenomRe: /\b(?:1\s*c(?:ents?)?|one\s+cent|penny|0\.01)\b/i,
    conflictSeriesRe: /\b(?:dime|quarter|half\s*dollar|dollar|nickel)\b/i,
  },
];

function findTitleRule(title: string): DenomRule | null {
  const t = (title || '').trim();
  if (!t) return null;
  for (const rule of DENOM_RULES) {
    if (rule.titleRe.test(t)) return rule;
  }
  return null;
}

export function detectTitleDenominationMismatch(
  title: string,
  denomination: string,
  series: string,
): TitleDenominationMismatch | null {
  const rule = findTitleRule(title);
  if (!rule) return null;
  const denom = (denomination || '').trim();
  const ser = (series || '').trim();
  const denomMismatch = Boolean(denom) && !rule.matchesDenomRe.test(denom);
  const seriesMismatch = Boolean(ser) && rule.conflictSeriesRe.test(ser);
  if (!denomMismatch && !seriesMismatch) return null;
  return {
    label: rule.label,
    expectedDenomination: rule.expectedDenomination,
    message: `Title says "${rule.label}" but fields still say ${denom || ser}. Sync to ${rule.expectedDenomination} before saving.`,
  };
}

export function syncFieldsFromTitle(
  title: string,
  current: { denomination: string; series: string; staticRefKey: string },
): { denomination: string; series: string; staticRefKey: string } {
  const t = (title || '').trim();
  if (/\b2026\b/i.test(t) && /\bemerging\s+liberty\b/i.test(t) && /\bdime\b/i.test(t)) {
    return {
      denomination: '10 Cents',
      series: 'Emerging Liberty',
      staticRefKey: 'us_emerging_liberty_dime_2026',
    };
  }
  const rule = findTitleRule(t);
  if (!rule) return current;
  const nextSeries =
    current.series && rule.conflictSeriesRe.test(current.series) ? '' : current.series;
  const nextRefKey =
    current.staticRefKey && rule.conflictSeriesRe.test(current.staticRefKey.replace(/_/g, ' '))
      ? ''
      : current.staticRefKey;
  return {
    denomination: rule.expectedDenomination,
    series: nextSeries,
    staticRefKey: nextRefKey,
  };
}
