/**
 * Cross-platform canonical item identity, weight, metal, and cert normalizer.
 * Mirrors backend `apps.catalog.canonical_identity` & OpenSpec `api-first-platform-standard`.
 */

const ASE_RE = /\b(?:AMERICAN\s+SILVER\s+EAGLE|SILVER\s+EAGLE)\b|\bASE\b/i;
const FRACTIONAL_QUARTER_RE =
  /\b(?:25\s*C|25\s*CENTS?|QUARTER\s+DOLLAR|STATE\s+QUARTER|WASHINGTON\s+QUARTER|STANDING\s+LIBERTY\s+QUARTER|ATB\s+QUARTER|AMERICA\s+THE\s+BEAUTIFUL)\b/i;
const FRACTIONAL_US_DENOM_RE =
  /\b(?:50\s*C|50\s*CENTS?|HALF\s+DOLLAR|25\s*C|25\s*CENTS?|QUARTER\s+DOLLAR|STATE\s+QUARTER|WASHINGTON\s+QUARTER|10\s*C|10\s*CENTS?|ONE\s+DIME|ROOSEVELT\s+DIME|MERCURY\s+DIME|5\s*C|5\s*CENTS?|FIVE\s+CENTS?|JEFFERSON\s+NICKEL|BUFFALO\s+NICKEL|1\s*C|1\s*CENT|ONE\s+CENT|LINCOLN\s+CENT)\b/i;
const FRACTIONAL_OR_MULTI_OZ_RE =
  /\b(?:1\/10|1\/8|1\/5|1\/4|1\/2|1\/20|1\/25|1\/50|1\/100|1\/200|1\/250|1\/400|1\/500|1\/1000|1\/2000|1\/4000|2\s*OZ|5\s*OZ|10\s*OZ|20\s*OZ|25\s*OZ|50\s*OZ|100\s*OZ|KILO|KILOGRAM|\d+\s*KG|TUBE|ROLL|MONSTER\s+BOX|LOT\s+OF)\b/i;
const PCGS_COMPOSITE_RE = /^(\d{3,8})\.(\d{1,2})\/(\d{7,9})$/;

const US_STATES = [
  'Delaware', 'Pennsylvania', 'New Jersey', 'Georgia', 'Connecticut',
  'Massachusetts', 'Maryland', 'South Carolina', 'New Hampshire', 'Virginia',
  'New York', 'North Carolina', 'Rhode Island', 'Vermont', 'Kentucky',
  'Tennessee', 'Ohio', 'Louisiana', 'Indiana', 'Mississippi',
  'Illinois', 'Alabama', 'Maine', 'Missouri', 'Arkansas',
  'Michigan', 'Florida', 'Texas', 'Iowa', 'Wisconsin',
  'California', 'Minnesota', 'Oregon', 'Kansas', 'West Virginia',
  'Nevada', 'Nebraska', 'Colorado', 'North Dakota', 'South Dakota',
  'Montana', 'Washington', 'Idaho', 'Wyoming', 'Utah',
  'Oklahoma', 'New Mexico', 'Arizona', 'Alaska', 'Hawaii',
] as const;

const US_STATE_RE = new RegExp(`\\b(${US_STATES.join('|')})\\b`, 'i');

function formatYearMint(year: string, mintMark: string): string {
  const yr = year.trim();
  const mm = mintMark.trim().toUpperCase();
  if (yr && mm && !yr.toUpperCase().endsWith(`-${mm}`)) return `${yr}-${mm}`;
  return yr;
}

function isCorrupted1ozWeight(wt: number, unit: string): boolean {
  if (unit === 'OZ_AVDP' && wt >= 0.9 && wt <= 1.1) return true;
  if ((unit === 'OZ_T' || unit === 'OZT' || unit === 'OZ') && wt > 0 && wt <= 0.05) return true;
  if (unit === 'G' && wt >= 25 && wt <= 40) return true;
  return wt <= 0;
}

export function canonicalizeClientCandidate<T extends Record<string, unknown>>(
  raw: T,
  ocrText = '',
): T {
  const cand: Record<string, unknown> = { ...raw };

  // 1. PCGS composite cert normalization
  const rawCert = String(cand.cert_number || '').trim();
  const pcgsMatch = rawCert.match(PCGS_COMPOSITE_RE);
  if (pcgsMatch) {
    cand.cert_number = pcgsMatch[3];
    if (!String(cand.grading_service || '').trim() || cand.grading_service === 'NONE') {
      cand.grading_service = 'PCGS';
    }
  }

  // 2. Valid grading_service implies SLAB unless PAPER/CARD
  const srv = String(cand.grading_service || 'NONE').trim().toUpperCase();
  const cat = String(cand.category || '').trim().toUpperCase();
  if (srv && srv !== 'NONE' && srv !== 'UNKNOWN' && cat !== 'PAPER' && cat !== 'CARD') {
    cand.category = 'SLAB';
  }

  const title = String(cand.title || cand.name || '').trim();
  const series = String(cand.series || '').trim();
  const denom = String(cand.denomination || '').trim();
  const notes = String(cand.notes || '').trim();
  const grade = String(cand.grade || '').trim();
  const country = String(cand.country || '').trim();
  const yearRaw = String(cand.year || '').trim();
  const yearMatch = yearRaw.match(/\b(1[7-9]\d{2}|20[0-3]\d)\b/);
  const yearNorm = yearMatch ? yearMatch[1] : '';
  const yrInt = yearNorm ? Number.parseInt(yearNorm, 10) : null;
  let mintMark = String(cand.mint_mark || '').trim().toUpperCase();
  if (!mintMark) {
    const ym = `${yearRaw} ${title}`.match(/\b(?:1[7-9]\d{2}|20[0-3]\d)-([PDSWOC]{1,2})\b/i);
    if (ym) mintMark = ym[1].toUpperCase();
  }

  // 3. Fractional U.S. coin vs. American Silver Eagle guard
  const evidenceBlob = `${denom} ${notes} ${ocrText}`;
  if (ASE_RE.test(`${title} ${series}`) && FRACTIONAL_US_DENOM_RE.test(evidenceBlob)) {
    if (FRACTIONAL_QUARTER_RE.test(evidenceBlob)) {
      cand.country = 'United States';
      cand.mint_or_refiner = 'U.S. Mint';
      cand.denomination = '25 Cents';
      let matchedState = '';
      if (yrInt !== null && yrInt >= 1999 && yrInt <= 2008) {
        const sm = `${notes} ${ocrText}`.match(US_STATE_RE);
        if (sm && !(sm[1].toLowerCase() === 'washington' && yrInt !== 2007)) {
          matchedState = US_STATES.find((s) => s.toLowerCase() === sm[1].toLowerCase()) || '';
        }
      }
      const titleSeries = matchedState ? `${matchedState} State Quarter` : 'Washington Quarter';
      cand.series = matchedState ? '50 State Quarters' : 'Washington Quarter';
      const ymPrefix = formatYearMint(yearNorm, mintMark);
      cand.title = ymPrefix ? `${ymPrefix} ${titleSeries}` : titleSeries;

      const isSilverCue = /\bSILVER\b/i.test(`${notes} ${ocrText} ${grade}`);
      if (yrInt !== null && yrInt <= 1964) {
        cand.metal_type = 'SILVER';
        cand.purity = 0.9;
        cand.weight_value = 6.25;
        cand.weight_unit = 'G';
      } else if (yrInt === 1976 && isSilverCue) {
        cand.metal_type = 'SILVER';
        cand.purity = 0.4;
        cand.weight_value = 5.75;
        cand.weight_unit = 'G';
      } else if (yrInt !== null && yrInt >= 2019 && isSilverCue) {
        cand.metal_type = 'SILVER';
        cand.purity = 0.999;
        cand.weight_value = 6.343;
        cand.weight_unit = 'G';
      } else if (yrInt !== null && yrInt >= 1992 && yrInt <= 2018 && isSilverCue) {
        cand.metal_type = 'SILVER';
        cand.purity = 0.9;
        cand.weight_value = 6.25;
        cand.weight_unit = 'G';
      } else {
        cand.metal_type = 'NONE';
        cand.purity = 0;
        cand.weight_value = 5.67;
        cand.weight_unit = 'G';
      }
      return cand as T;
    }

    if (ASE_RE.test(series)) cand.series = '';
    if (ASE_RE.test(title)) cand.title = title.replace(ASE_RE, '').replace(/^[\s\-–—]+|[\s\-–—]+$/g, '') || yearNorm;
  }

  // 4. 1 oz American Silver Eagle standardization (without fractional/multi-oz cues)
  const fullBlob = `${title} ${series} ${notes} ${denom}`;
  if (
    ASE_RE.test(`${title} ${series}`) &&
    !FRACTIONAL_OR_MULTI_OZ_RE.test(fullBlob) &&
    !FRACTIONAL_US_DENOM_RE.test(fullBlob) &&
    (yrInt === null || yrInt >= 1986)
  ) {
    const wt = Number(cand.weight_value || 0);
    const unit = String(cand.weight_unit || 'OZ_T').toUpperCase();
    if (isCorrupted1ozWeight(wt, unit) || (unit === 'OZ_T' && Math.abs(wt - 1.0) <= 0.05)) {
      cand.country = 'United States';
      cand.mint_or_refiner = 'U.S. Mint';
      cand.denomination = '$1';
      cand.series = 'American Silver Eagle';
      cand.metal_type = 'SILVER';
      cand.purity = 0.999;
      cand.weight_value = 1;
      cand.weight_unit = 'OZ_T';
    }
    return cand as T;
  }

  // 5. U.S. circulating & silver proof gram/metal standardization
  const isUsCtx =
    !country || country.toLowerCase().includes('united states') || country.toLowerCase() === 'us';
  if (isUsCtx) {
    const dU = denom.toUpperCase();
    const wt = Number(cand.weight_value || 0);
    const unit = String(cand.weight_unit || '').toUpperCase();
    const hasOzErr = (unit === 'OZ_T' || unit === 'OZT' || unit === 'OZ' || unit === 'OZ_AVDP') && wt > 0;
    const isSilverCue = /\bSILVER\b/i.test(`${title} ${notes} ${ocrText}`) && !/\bCLAD\b/i.test(`${title} ${notes}`);

    if ((dU === '50C' || dU === '50 CENTS' || dU === 'HALF DOLLAR') && yrInt !== null && yrInt >= 1965 && yrInt <= 1970) {
      cand.metal_type = 'SILVER';
      cand.purity = 0.4;
      cand.weight_value = 11.5;
      cand.weight_unit = 'G';
    } else if (
      (dU === '50C' || dU === '50 CENTS' || dU === 'HALF DOLLAR') &&
      yrInt !== null && yrInt >= 1971 && !isSilverCue && (hasOzErr || wt <= 0 || wt > 13)
    ) {
      cand.metal_type = 'NONE';
      cand.purity = 0;
      cand.weight_value = 11.34;
      cand.weight_unit = 'G';
    } else if ((dU === '25C' || dU === '25 CENTS' || dU === 'QUARTER') && yrInt !== null && yrInt >= 1965 && !isSilverCue && hasOzErr) {
      cand.metal_type = 'NONE';
      cand.purity = 0;
      cand.weight_value = 5.67;
      cand.weight_unit = 'G';
    } else if ((dU === '5C' || dU === '5 CENTS' || dU === 'NICKEL' || dU === 'FIVE CENTS') && hasOzErr) {
      cand.metal_type = 'NONE';
      cand.purity = 0;
      cand.weight_value = 5.0;
      cand.weight_unit = 'G';
    } else if (/eisenhower/i.test(`${title} ${series}`) && (Number(cand.purity || 0) > 0.5 || hasOzErr || wt <= 0 || wt < 10)) {
      if (isSilverCue && mintMark === 'S') {
        cand.metal_type = 'SILVER';
        cand.purity = 0.4;
        cand.weight_value = 24.59;
        cand.weight_unit = 'G';
      } else {
        cand.metal_type = 'NONE';
        cand.purity = 0;
        cand.weight_value = 22.68;
        cand.weight_unit = 'G';
      }
    } else if ((/indian\s+head/i.test(`${title} ${series}`) || dU === '1C' || dU === '1 CENT' || dU === 'CENT') && (yrInt === null || yrInt < 1982) && yrInt !== 1943 && hasOzErr) {
      cand.metal_type = 'NONE';
      cand.purity = 0;
      cand.weight_value = 3.11;
      cand.weight_unit = 'G';
    }
  }

  // 6. Title hygiene across categories (strip packaging/slab grade noise, normalize Year-Mint)
  if (cand.title) {
    let cleanTitle = String(cand.title)
      .replace(/\s*\(?\b(?:in\s+)?(?:2\s*x\s*2\s*(?:flip|flap|holder)?|cardboard\s+flip|acrylic\s+capsule)\b\)?/gi, '')
      .replace(/\s*\((?:PCGS|NGC|CACG|ANACS|ICG|SEGS|PMG|PSA|BGS|CGC|SGC|TAG|INB|NNC|SGS)\b[^)]*\)\s*$/i, '')
      .replace(/\s{2,}/g, ' ')
      .trim()
      .replace(/[\s\-–—,.]+$/, '');
    if (yearNorm && mintMark) {
      cleanTitle = cleanTitle
        .replace(new RegExp(`^${yearNorm}\\s+${mintMark}\\b`), `${yearNorm}-${mintMark}`)
        .replace(new RegExp(`^${yearNorm}\\s+(?!-)`), `${yearNorm}-${mintMark} `);
    }
    cand.title = cleanTitle;
  }

  return cand as T;
}
