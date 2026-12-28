export interface GeigerBarCheckInput {
  title?: string | null;
  name?: string | null;
  mint_or_refiner?: string | null;
  series?: string | null;
  taxonomy_path?: string | null;
  metal_type?: string | null;
  category?: string | null;
}

export const GEIGER_SERIAL_REQUIRED_MESSAGE =
  'Geiger Silver Bars have a serial number stamped on the back. Please record it before saving to prevent duplicate scans.';

const GRADE_PREFIXES = ['MS', 'PR', 'PF', 'AU', 'VF', 'XF', 'SP', 'AG', 'VG', 'GD', 'FR', 'PO'];
const NON_SILVER_METALS = ['gold', 'copper', 'platinum', 'palladium'];

export function normalizeSerialForCompare(raw?: string | null): string {
  return String(raw || '')
    .trim()
    .replace(/[\s-]+/g, '')
    .toUpperCase();
}

export function isGeigerSilverBar(input: GeigerBarCheckInput): boolean {
  const cat = String(input.category || '')
    .trim()
    .toUpperCase();
  if (cat === 'PAPER' || cat === 'CARD') return false;

  const blob = [
    input.title,
    input.name,
    input.mint_or_refiner,
    input.series,
    input.taxonomy_path,
  ]
    .map((v) => String(v || ''))
    .join(' ')
    .toLowerCase();

  if (!blob.includes('geiger')) return false;

  const metal = String(input.metal_type || '')
    .trim()
    .toUpperCase();
  if (metal === 'SILVER') return true;
  if (metal === '' || metal === 'NONE') {
    const hasSilver = blob.includes('silver') || blob.includes('feinsilber');
    const hasOther = NON_SILVER_METALS.some((m) => blob.includes(m));
    return hasSilver && !hasOther;
  }
  return false;
}

/**
 * Extract stamped bullion bar serial numbers (e.g. "A 1234567", "A1234567",
 * "B012345", or labeled "S/N: ..."). Excludes grade prefixes, fineness (.999),
 * years, and weights.
 */
export function extractBarSerials(text: string): string[] {
  const found = new Set<string>();
  const upper = String(text || '').toUpperCase();

  const labeledRe =
    /\b(?:SERIAL\s*(?:NO\.?|NUM(?:BER)?|#)?|S\/N|SN)\s*[:#]?\s*([A-Z0-9][A-Z0-9\-/]{3,23})\b/g;
  let match: RegExpExecArray | null;
  while ((match = labeledRe.exec(upper)) !== null) {
    const cleaned = match[1].replace(/\s+/g, '');
    if (cleaned && cleaned !== '999' && cleaned !== '9999') {
      found.add(cleaned);
    }
  }

  const stampedRe = /\b([A-Z]\s?\d{6,8})\b/g;
  while ((match = stampedRe.exec(upper)) !== null) {
    const cleaned = match[1].replace(/\s+/g, '');
    if (!GRADE_PREFIXES.some((p) => cleaned.startsWith(p))) {
      found.add(cleaned);
    }
  }

  return Array.from(found);
}
