import StackersIosNative, {
  type NativeVisionBarcode,
  type NativeVisionRectangle,
  type NativeVisionTextBlock,
} from 'stackers-ios-native';
import { parseSlabBarcode, type ParsedSlabBarcode } from '../lib/certPatterns';
import { extractBarSerials } from '../utils/barSerial';

export interface ParsedImageBarcode extends NativeVisionBarcode {
  parsed: ParsedSlabBarcode | null;
}

export interface OnDeviceOcrResult {
  available: boolean;
  blocks: NativeVisionTextBlock[];
  fullText: string;
  serialCandidates: string[];
  certCandidates: ParsedSlabBarcode[];
}

export interface CombinedOnDeviceOcrResult {
  available: boolean;
  fullText: string;
  cert: ParsedSlabBarcode | null;
  serialCandidates: string[];
  certCandidates: ParsedSlabBarcode[];
  barcodes: ParsedImageBarcode[];
}

const MAX_ONBOARD_OCR_CHARS = 4000;
const US_SERIAL_RE = /\b([A-L*]\s?\d{8}\s?[A-Z*])(?![A-Z0-9*])/g;

export function extractBanknoteSerials(text: string): string[] {
  const found = new Set<string>();
  const upper = (text || '').toUpperCase();
  let match: RegExpExecArray | null;
  US_SERIAL_RE.lastIndex = 0;
  while ((match = US_SERIAL_RE.exec(upper)) !== null) {
    found.add(match[1].replace(/\s+/g, ''));
  }
  return Array.from(found);
}

export function isNativeVisionAvailable(): boolean {
  return Boolean(StackersIosNative?.recognizeImageText);
}

export async function recognizeImageText(uri: string): Promise<OnDeviceOcrResult> {
  if (!StackersIosNative?.recognizeImageText) {
    return {
      available: false,
      blocks: [],
      fullText: '',
      serialCandidates: [],
      certCandidates: [],
    };
  }
  const blocks = await StackersIosNative.recognizeImageText(uri);
  const fullText = blocks.map((b) => b.text).join('\n');
  const serialCandidates = Array.from(
    new Set([...extractBanknoteSerials(fullText), ...extractBarSerials(fullText)]),
  );
  const certCandidates: ParsedSlabBarcode[] = [];
  for (const b of blocks) {
    const parsed = parseSlabBarcode(b.text, fullText);
    if (parsed && !certCandidates.some((c) => c.cert_number === parsed.cert_number)) {
      certCandidates.push(parsed);
    }
  }
  return { available: true, blocks, fullText, serialCandidates, certCandidates };
}

export async function detectImageBarcodes(uri: string): Promise<ParsedImageBarcode[]> {
  if (!StackersIosNative?.detectImageBarcodes) return [];
  const raw = await StackersIosNative.detectImageBarcodes(uri);
  return raw.map((b) => ({
    ...b,
    parsed: parseSlabBarcode(b.value),
  }));
}

export async function detectDocumentRectangle(uri: string): Promise<NativeVisionRectangle | null> {
  if (!StackersIosNative?.detectDocumentRectangle) return null;
  return StackersIosNative.detectDocumentRectangle(uri);
}

export async function liftSubjectFromImage(uri: string): Promise<string | null> {
  if (!StackersIosNative?.liftSubjectMask) return null;
  return StackersIosNative.liftSubjectMask(uri);
}

/**
 * Run on-device Vision OCR and barcode detection across all supplied photo URIs,
 * merging deduplicated text lines and re-parsing barcodes with full cross-side context.
 */
export async function extractOnDeviceScanInfo(
  uris: Array<string | null | undefined>,
): Promise<CombinedOnDeviceOcrResult> {
  const cleanUris = uris.filter((u): u is string => Boolean(u && u.trim()));
  if (!cleanUris.length || !isNativeVisionAvailable()) {
    return {
      available: false,
      fullText: '',
      cert: null,
      serialCandidates: [],
      certCandidates: [],
      barcodes: [],
    };
  }

  // Process photos sequentially to avoid 4 concurrent CGImage/Vision allocations (Jetsam risk).
  const results: Array<{ ocr: OnDeviceOcrResult; barcodes: ParsedImageBarcode[] }> = [];
  for (const u of cleanUris) {
    const ocr = await recognizeImageText(u).catch(
      (): OnDeviceOcrResult => ({
        available: false,
        blocks: [],
        fullText: '',
        serialCandidates: [],
        certCandidates: [],
      }),
    );
    const barcodes = await detectImageBarcodes(u).catch((): ParsedImageBarcode[] => []);
    results.push({ ocr, barcodes });
  }

  const lines: string[] = [];
  const seenLines = new Set<string>();
  for (const r of results) {
    for (const rawLine of (r.ocr.fullText || '').split(/\r?\n/)) {
      const trimmed = rawLine.trim();
      if (!trimmed) continue;
      const key = trimmed.toLowerCase();
      if (!seenLines.has(key)) {
        seenLines.add(key);
        lines.push(trimmed);
      }
    }
  }
  const fullText = lines.join('\n').slice(0, MAX_ONBOARD_OCR_CHARS);

  const barcodes: ParsedImageBarcode[] = results.flatMap((r) =>
    r.barcodes.map((b) => {
      if (b.parsed && b.parsed.grading_service) return b;
      const reparsed = parseSlabBarcode(b.value, fullText);
      return reparsed ? { ...b, parsed: reparsed } : b;
    }),
  );

  const certCandidates: ParsedSlabBarcode[] = [];
  for (const r of results) {
    for (const c of r.ocr.certCandidates) {
      if (!certCandidates.some((existing) => existing.cert_number === c.cert_number)) {
        certCandidates.push(c);
      }
    }
  }

  const cert = barcodes.find((b) => b.parsed)?.parsed ?? certCandidates[0] ?? null;

  const serialCandidates = Array.from(
    new Set([
      ...results.flatMap((r) => r.ocr.serialCandidates),
      ...extractBanknoteSerials(fullText),
      ...extractBarSerials(fullText),
    ]),
  );

  return {
    available: results.some((r) => r.ocr.available),
    fullText,
    cert,
    serialCandidates,
    certCandidates,
    barcodes,
  };
}
