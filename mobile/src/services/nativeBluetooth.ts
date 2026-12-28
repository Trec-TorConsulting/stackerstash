import StackersIosNative, { type NativeBleDevice } from 'stackers-ios-native';

export interface BleLabelInput {
  title: string;
  subtitle?: string;
  barcode?: string;
  price?: string;
}

/**
 * Parse Bluetooth SIG Weight Measurement (0x2A9D) or plain ASCII gram payload.
 * Returns grams rounded to 2 decimal places, or null if unrecognizable.
 */
export function parseBleWeightBytes(bytes: number[]): number | null {
  if (!bytes || !bytes.length) return null;

  // Try ASCII gram string first (many pocket scales broadcast e.g. "31.10g\r\n")
  const ascii = bytes.map((b) => String.fromCharCode(b)).join('').trim();
  const asciiMatch = ascii.match(/(\d+(?:\.\d+)?)\s*(ozt|oz|gr|g)?/i);
  if (asciiMatch && /^[+\-\s]*\d+(?:\.\d+)?\s*(ozt|oz|gr|g)?$/i.test(ascii)) {
    const val = parseFloat(asciiMatch[1]);
    const unit = (asciiMatch[2] || 'g').toLowerCase();
    if (!Number.isFinite(val)) return null;
    if (unit === 'ozt') return Math.round(val * 31.1035 * 100) / 100;
    if (unit === 'oz') return Math.round(val * 28.3495 * 100) / 100;
    return Math.round(val * 100) / 100;
  }

  // Fallback: Bluetooth SIG 0x2A9D Weight Measurement (flags byte + uint16 LE)
  if (bytes.length >= 3) {
    const flags = bytes[0];
    const raw = bytes[1] | (bytes[2] << 8);
    const isImperial = (flags & 0x01) === 1;
    const kgOrLb = raw * (isImperial ? 0.01 : 0.005);
    const grams = isImperial ? kgOrLb * 453.592 : kgOrLb * 1000;
    return Math.round(grams * 100) / 100;
  }

  return null;
}

function sanitizeTspl(value: string): string {
  return value.replace(/["\\\r\n]/g, ' ').trim().slice(0, 40);
}

/** Build a 2" x 1" (50mm x 25mm) TSPL thermal label command string. */
export function buildThermalLabelTspl(label: BleLabelInput): string {
  const title = sanitizeTspl(label.title || 'Stacker Stash Item');
  const subtitle = sanitizeTspl(label.subtitle || '');
  const barcode = sanitizeTspl(label.barcode || '');
  const price = sanitizeTspl(label.price || '');

  const lines = [
    'SIZE 50 mm, 25 mm',
    'GAP 2 mm, 0 mm',
    'DIRECTION 1',
    'CLS',
    `TEXT 16,12,"2",0,1,1,"${title}"`,
  ];
  if (subtitle) {
    lines.push(`TEXT 16,42,"1",0,1,1,"${subtitle}"`);
  }
  if (price) {
    lines.push(`TEXT 16,66,"2",0,1,1,"${price}"`);
  }
  if (barcode) {
    lines.push(`BARCODE 16,102,"128",48,1,0,2,2,"${barcode}"`);
  }
  lines.push('PRINT 1,1', '');
  return lines.join('\r\n');
}

function utf8ToBase64(text: string): string {
  const bytes = encodeURIComponent(text).replace(/%([0-9A-F]{2})/g, (_, p1) =>
    String.fromCharCode(parseInt(p1, 16)),
  );
  if (typeof globalThis.btoa === 'function') {
    return globalThis.btoa(bytes);
  }
  // eslint-disable-next-line @typescript-eslint/no-var-requires
  return Buffer.from(text, 'utf8').toString('base64');
}

export function isBleAvailable(): boolean {
  return Boolean(StackersIosNative?.scanBleDevices);
}

export async function scanBleDevices(
  kind: 'scale' | 'printer' | 'all',
  timeoutMs = 3000,
): Promise<NativeBleDevice[]> {
  if (!StackersIosNative?.scanBleDevices) {
    throw new Error('Bluetooth LE is only available on physical iOS hardware.');
  }
  return StackersIosNative.scanBleDevices(kind, timeoutMs);
}

export async function readBleScaleGrams(
  peripheralId: string,
  timeoutMs = 6000,
): Promise<number | null> {
  if (!StackersIosNative?.readBleScaleWeight) {
    throw new Error('BLE scale reading is unavailable on this device.');
  }
  const resp = await StackersIosNative.readBleScaleWeight(peripheralId, timeoutMs);
  return parseBleWeightBytes(resp?.rawBytes ?? []);
}

export async function printBleLabel(
  peripheralId: string,
  label: BleLabelInput,
): Promise<{ ok: boolean; bytesWritten: number }> {
  if (!StackersIosNative?.printBleThermalLabel) {
    throw new Error('BLE thermal printing is unavailable on this device.');
  }
  const tspl = buildThermalLabelTspl(label);
  const b64 = utf8ToBase64(tspl);
  return StackersIosNative.printBleThermalLabel(peripheralId, b64);
}
