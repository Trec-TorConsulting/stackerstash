import StackersIosNative, { type NativeNfcReadResult } from 'stackers-ios-native';
import { parseSlabBarcode, type ParsedSlabBarcode } from '../lib/certPatterns';

export interface ParsedNfcScan {
  raw: NativeNfcReadResult;
  url: string | null;
  text: string | null;
  parsedCert: ParsedSlabBarcode | null;
  isStackerTag: boolean;
}

export function isNfcSupported(): boolean {
  try {
    return Boolean(StackersIosNative?.isNfcAvailable?.());
  } catch {
    return false;
  }
}

export function parseNfcPayload(raw: NativeNfcReadResult): ParsedNfcScan {
  const url = raw.url || null;
  const text = raw.text || null;
  const parsedCert = url ? parseSlabBarcode(url) : text ? parseSlabBarcode(text) : null;
  const isStackerTag = Boolean(
    url && (url.includes('stackerstash.com') || url.startsWith('stackerstash://')),
  );
  return { raw, url, text, parsedCert, isStackerTag };
}

export async function scanNfcTag(
  prompt = 'Hold your iPhone near the NFC slab or container tag.',
): Promise<ParsedNfcScan> {
  if (!StackersIosNative?.readNfcTag) {
    throw new Error('NFC scanning is not available on this device.');
  }
  const raw = await StackersIosNative.readNfcTag(prompt);
  return parseNfcPayload(raw);
}

export async function writeNfcTagUrl(
  url: string,
  prompt = 'Hold your iPhone near a writable NFC tag.',
): Promise<{ ok: boolean; url: string }> {
  if (!StackersIosNative?.writeNfcTagUrl) {
    throw new Error('NFC writing is not available on this device.');
  }
  if (!url || !/^https?:\/\/|^stackerstash:\/\//i.test(url)) {
    throw new Error('Invalid NFC URL payload.');
  }
  return StackersIosNative.writeNfcTagUrl(url, prompt);
}
