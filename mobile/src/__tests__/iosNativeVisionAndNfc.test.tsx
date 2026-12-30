import React from 'react';
import { render, fireEvent, waitFor } from '@testing-library/react-native';
import * as NativeMod from 'stackers-ios-native';
import {
  detectDocumentRectangle,
  detectImageBarcodes,
  extractBanknoteSerials,
  extractOnDeviceScanInfo,
  isNativeVisionAvailable,
  liftSubjectFromImage,
  recognizeImageText,
} from '../services/nativeVision';
import {
  isNfcSupported,
  parseNfcPayload,
  scanNfcTag,
  writeNfcTagUrl,
} from '../services/nativeNfc';
import { EmergencyScreen } from '../screens/more/parityScreens';
import { parityApi } from '../services/parityApi';

jest.mock('../hooks/useWorkspacePermissions', () => ({
  useWorkspacePermissions: () => ({ canEdit: true, isOwner: true }),
}));

jest.mock('../services/parityApi', () => ({
  parityApi: {
    listBeneficiaries: jest.fn(async () => []),
    listEmergencyTags: jest.fn(async () => [
      { id: 'tag-1', container_name: 'Safe A', nfc_payload: 'https://stackerstash.com/t/abc' },
    ]),
  },
}));

describe('iOS Native Vision & Core NFC', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (NativeMod as any).default = null;
  });

  it('extracts US banknote serial numbers including star notes', () => {
    expect(extractBanknoteSerials('SERIES 2017A  A 12345678 *  B87654321C')).toEqual([
      'A12345678*',
      'B87654321C',
    ]);
  });

  it('gracefully falls back when native Vision bridge is absent', async () => {
    expect(isNativeVisionAvailable()).toBe(false);
    expect((await recognizeImageText('file:///a.jpg')).available).toBe(false);
    expect(await detectImageBarcodes('file:///a.jpg')).toEqual([]);
    expect(await detectDocumentRectangle('file:///a.jpg')).toBeNull();
    expect(await liftSubjectFromImage('file:///a.jpg')).toBeNull();
  });

  it('runs OCR, barcode parsing, rectangle detection, and subject lifting via native Vision', async () => {
    (NativeMod as any).default = {
      recognizeImageText: jest.fn(async () => [
        {
          text: 'https://www.pcgs.com/cert/48291045',
          confidence: 0.99,
          box: { x: 0.1, y: 0.1, width: 0.5, height: 0.1 },
        },
        {
          text: 'L12345678A',
          confidence: 0.95,
          box: { x: 0.1, y: 0.3, width: 0.3, height: 0.1 },
        },
      ]),
      detectImageBarcodes: jest.fn(async () => [
        {
          value: 'https://www.ngccoin.com/certlookup/1234567-001/',
          symbology: 'VNBarcodeSymbologyQR',
          box: { x: 0, y: 0, width: 0.2, height: 0.2 },
        },
      ]),
      detectDocumentRectangle: jest.fn(async () => ({
        confidence: 0.9,
        topLeft: { x: 0, y: 0 },
        topRight: { x: 1, y: 0 },
        bottomLeft: { x: 0, y: 1 },
        bottomRight: { x: 1, y: 1 },
      })),
      liftSubjectMask: jest.fn(async () => 'file:///tmp/cutout.png'),
    };

    expect(isNativeVisionAvailable()).toBe(true);
    const ocr = await recognizeImageText('file:///slab.jpg');
    expect(ocr.certCandidates[0]?.cert_number).toBe('48291045');
    expect(ocr.serialCandidates).toEqual(['L12345678A']);

    const barcodes = await detectImageBarcodes('file:///slab.jpg');
    expect(barcodes[0]?.parsed?.grading_service).toBe('NGC');

    const rect = await detectDocumentRectangle('file:///note.jpg');
    expect(rect?.confidence).toBe(0.9);

    expect(await liftSubjectFromImage('file:///coin.jpg')).toBe('file:///tmp/cutout.png');
  });

  it('merges multi-side OCR text, reparses barcodes with cross-side context, and handles failures gracefully', async () => {
    expect(await extractOnDeviceScanInfo([])).toEqual({
      available: false,
      fullText: '',
      cert: null,
      serialCandidates: [],
      certCandidates: [],
      barcodes: [],
    });
    expect(await extractOnDeviceScanInfo(['file:///a.jpg'])).toMatchObject({
      available: false,
      fullText: '',
      cert: null,
    });

    (NativeMod as any).default = {
      recognizeImageText: jest.fn(async (uri: string) => {
        if (uri.includes('bad')) throw new Error('ocr error');
        if (uri.includes('front')) {
          return [
            { text: 'NGC', confidence: 0.99, box: { x: 0, y: 0, width: 0.2, height: 0.1 } },
            { text: '   ', confidence: 0.5, box: { x: 0, y: 0, width: 0.1, height: 0.1 } },
            { text: '2021 Morgan Dollar', confidence: 0.98, box: { x: 0, y: 0.2, width: 0.5, height: 0.1 } },
          ];
        }
        return [
          { text: 'ngc', confidence: 0.95, box: { x: 0, y: 0, width: 0.2, height: 0.1 } },
          { text: 'A 1234567', confidence: 0.94, box: { x: 0, y: 0.4, width: 0.3, height: 0.1 } },
          { text: 'https://www.pcgs.com/cert/48291045', confidence: 0.96, box: { x: 0, y: 0.5, width: 0.5, height: 0.1 } },
        ];
      }),
      detectImageBarcodes: jest.fn(async (uri: string) => {
        if (uri.includes('bad')) throw new Error('barcode error');
        if (uri.includes('back')) {
          return [
            {
              value: '6255905-034',
              symbology: 'VNBarcodeSymbologyCode128',
              box: { x: 0, y: 0, width: 0.4, height: 0.2 },
            },
          ];
        }
        return [];
      }),
    };

    const combined = await extractOnDeviceScanInfo([
      'file:///front.jpg',
      'file:///back.jpg',
      'file:///bad.jpg',
    ]);
    expect(combined.available).toBe(true);
    expect(combined.fullText).toBe(
      'NGC\n2021 Morgan Dollar\nA 1234567\nhttps://www.pcgs.com/cert/48291045',
    );
    expect(combined.cert?.cert_number).toBe('6255905-034');
    expect(combined.cert?.grading_service).toBe('NGC');
    expect(combined.serialCandidates).toContain('A1234567');
    expect(combined.certCandidates.map((c) => c.cert_number)).toContain('48291045');
  });

  it('parses, scans, and writes NFC NDEF URLs safely', async () => {
    expect(isNfcSupported()).toBe(false);
    await expect(scanNfcTag()).rejects.toThrow(/not available/i);
    await expect(writeNfcTagUrl('https://stackerstash.com/t/1')).rejects.toThrow(/not available/i);

    const parsed = parseNfcPayload({
      url: 'https://www.pcgs.com/cert/99887766',
      text: null,
      records: [{ kind: 'uri', value: 'https://www.pcgs.com/cert/99887766' }],
    });
    expect(parsed.parsedCert?.grading_service).toBe('PCGS');
    expect(parsed.isStackerTag).toBe(false);

    (NativeMod as any).default = {
      isNfcAvailable: () => true,
      readNfcTag: jest.fn(async () => ({
        url: 'https://stackerstash.com/t/abc',
        text: null,
        records: [{ kind: 'uri', value: 'https://stackerstash.com/t/abc' }],
      })),
      writeNfcTagUrl: jest.fn(async (url: string) => ({ ok: true, url })),
    };

    expect(isNfcSupported()).toBe(true);
    const scan = await scanNfcTag();
    expect(scan.isStackerTag).toBe(true);
    await expect(writeNfcTagUrl('not-a-url')).rejects.toThrow(/Invalid NFC URL/i);
    expect(await writeNfcTagUrl('https://stackerstash.com/t/abc')).toEqual({
      ok: true,
      url: 'https://stackerstash.com/t/abc',
    });
  });

  it('renders EmergencyScreen NFC scan and write controls', async () => {
    (NativeMod as any).default = {
      isNfcAvailable: () => true,
      readNfcTag: jest.fn(async () => ({
        url: 'https://stackerstash.com/t/abc',
        text: null,
        records: [],
      })),
      writeNfcTagUrl: jest.fn(async (url: string) => ({ ok: true, url })),
    };

    const { getByTestId, findByText, findByTestId } = await render(<EmergencyScreen />);
    expect(await findByText('Safe A')).toBeTruthy();
    expect(parityApi.listEmergencyTags).toHaveBeenCalled();

    fireEvent.press(getByTestId('emergency-nfc-scan-btn'));
    await waitFor(() =>
      expect(getByTestId('emergency-nfc-status').props.children).toMatch(/Read URL/),
    );

    fireEvent.press(getByTestId('emergency-screen-row-0'));
    fireEvent.press(await findByTestId('emergency-nfc-write-btn'));
    await waitFor(() => expect((NativeMod as any).default.writeNfcTagUrl).toHaveBeenCalled());
  });
});
