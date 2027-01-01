import React from 'react';
import { Alert } from 'react-native';
import { render, fireEvent, waitFor } from '@testing-library/react-native';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import * as NativeMod from 'stackers-ios-native';
import {
  extractBarSerials,
  GEIGER_SERIAL_REQUIRED_MESSAGE,
  isGeigerSilverBar,
  normalizeSerialForCompare,
} from '../utils/barSerial';
import { recognizeImageText } from '../services/nativeVision';
import { ScanReviewScreen } from '../screens/scan/ScanReviewScreen';
import { api } from '../services/api';

jest.mock('../hooks/useWorkspacePermissions', () => ({
  useWorkspacePermissions: () => ({ canEdit: true, isOwner: true }),
}));

jest.mock('../context/AuthContext', () => ({
  useAuth: () => ({
    user: { id: 'u1', experience_mode: 'PRO' },
    currentWorkspace: { id: 'ws1', name: 'Main Vault' },
  }),
}));

jest.mock('../hooks/useNetworkStatus', () => ({
  isDeviceOffline: jest.fn(async () => false),
}));

jest.mock('../scan/normalizeImage', () => ({
  normalizeImage: jest.fn(async (uri: string) => uri),
}));

jest.mock('../scan/assist/reviewGlare', () => ({
  evaluateImageUriGlare: jest.fn(async () => ({ hasGlare: false })),
}));

jest.mock('../services/api', () => {
  const actual = jest.requireActual('../services/api');
  return {
    ...actual,
    api: {
      getBillingStatus: jest.fn(async () => ({})),
      getCredentials: jest.fn(async () => []),
      getItems: jest.fn(async () => []),
      createItem: jest.fn(async (p: any) => ({ id: 'new-1', ...p })),
      uploadPhoto: jest.fn(async () => ({})),
      appraiseItem: jest.fn(async () => ({})),
    },
  };
});

function wrap(ui: React.ReactElement) {
  const qc = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={qc}>{ui}</QueryClientProvider>;
}

describe('Geiger Silver Bar serial number capture & duplicate tracking (mobile)', () => {
  beforeEach(() => {
    jest.clearAllMocks();
    (NativeMod as any).default = null;
  });

  it('normalizes serials and identifies Geiger Silver Bars accurately', () => {
    expect(normalizeSerialForCompare('A 1234567')).toBe('A1234567');
    expect(normalizeSerialForCompare('a-123-4567')).toBe('A1234567');
    expect(normalizeSerialForCompare(null)).toBe('');

    expect(
      isGeigerSilverBar({
        title: 'Geiger Edelmetalle 1 oz Silver Square',
        metal_type: 'SILVER',
        category: 'BAR',
      }),
    ).toBe(true);
    expect(
      isGeigerSilverBar({
        title: 'Geiger 100g Feinsilber',
        metal_type: 'NONE',
        category: 'BAR',
      }),
    ).toBe(true);
    expect(
      isGeigerSilverBar({
        title: 'Geiger 1 oz Gold Square',
        metal_type: 'GOLD',
        category: 'BAR',
      }),
    ).toBe(false);
    expect(
      isGeigerSilverBar({
        title: 'PAMP Suisse 1 oz Silver Bar',
        metal_type: 'SILVER',
        category: 'BAR',
      }),
    ).toBe(false);
  });

  it('extracts stamped and labeled bar serials via extractBarSerials and nativeVision', async () => {
    expect(extractBarSerials('GEIGER EDELMETALLE\nA 1234567\n.999 FINE SILVER')).toEqual([
      'A1234567',
    ]);
    expect(extractBarSerials('S/N: B-0045678\nMS65')).toEqual(['B-0045678']);

    (NativeMod as any).default = {
      recognizeImageText: jest.fn(async () => [
        {
          text: 'GEIGER EDELMETALLE A 9876543',
          confidence: 0.96,
          box: { x: 0, y: 0, width: 1, height: 0.2 },
        },
      ]),
      detectImageBarcodes: jest.fn(async () => []),
    };
    const res = await recognizeImageText('file:///back.jpg');
    expect(res.serialCandidates).toContain('A9876543');
  });

  it('blocks save for Geiger Silver Bar without serial, scans reverse-first OCR, warns on duplicate, and submits serial_number', async () => {
    (NativeMod as any).default = {
      recognizeImageText: jest.fn(async (uri: string) =>
        uri.includes('back')
          ? [
              {
                text: 'A 1234567',
                confidence: 0.98,
                box: { x: 0.1, y: 0.1, width: 0.4, height: 0.1 },
              },
            ]
          : [],
      ),
      detectImageBarcodes: jest.fn(async () => []),
    };
    (api.getItems as jest.Mock).mockResolvedValue([
      {
        id: 'dup-1',
        title: 'Existing Geiger 1 oz',
        category: 'BAR',
        serial_number: 'A-1234567',
      },
    ]);

    const alertSpy = jest.spyOn(Alert, 'alert');
    const { getByTestId, findByTestId, queryByTestId } = await render(
      wrap(
        <ScanReviewScreen
          route={{
            params: {
              captures: { obverseUri: 'file:///front.jpg', reverseUri: 'file:///back.jpg' },
              shapeMode: 'bar',
            },
          }}
          navigation={{ navigate: jest.fn(), goBack: jest.fn(), reset: jest.fn() }}
        />,
      ),
    );

    await fireEvent.changeText(getByTestId('item-name-input'), 'Geiger Edelmetalle 1 oz Silver Bar');

    // Automatic onboard OCR pre-populates serial_number (reverse-first) on scan mount
    await waitFor(() =>
      expect(getByTestId('serial-number-input').props.value).toBe('A1234567'),
    );
    expect((NativeMod as any).default.recognizeImageText.mock.calls[0][0]).toContain('back');

    // Clearing the serial triggers the Geiger required-serial guardrail and blocks save
    await fireEvent.changeText(getByTestId('serial-number-input'), '');
    expect(await findByTestId('geiger-serial-required-banner')).toBeTruthy();

    await fireEvent.press(getByTestId('save-to-vault-btn'));
    expect(alertSpy).toHaveBeenCalledWith('Serial Number Required', GEIGER_SERIAL_REQUIRED_MESSAGE);
    expect(api.createItem).not.toHaveBeenCalled();

    // Manual On-Device OCR / Remove Background buttons are removed (both run automatically)
    expect(queryByTestId('vision-ocr-btn')).toBeNull();
    expect(queryByTestId('vision-cutout-btn')).toBeNull();

    // Re-running AI Identify runs automatic On-Device OCR and repopulates serial_number
    await fireEvent.press(getByTestId('ai-identify-btn'));
    await waitFor(() =>
      expect(getByTestId('serial-number-input').props.value).toBe('A1234567'),
    );

    // Live debounced duplicate check catches "A-1234567" vs "A1234567"
    expect(await findByTestId('duplicate-serial-banner')).toBeTruthy();

    // Change to unique serial and save
    (api.getItems as jest.Mock).mockResolvedValue([]);
    await fireEvent.changeText(getByTestId('serial-number-input'), 'Z9998887');
    await waitFor(
      () => expect(api.getItems).toHaveBeenCalledWith({ q: 'Z9998887' }),
      { timeout: 2500 },
    );
    await fireEvent.press(getByTestId('save-to-vault-btn'));
    await waitFor(() =>
      expect(api.createItem).toHaveBeenCalledWith(
        expect.objectContaining({ serial_number: 'Z9998887' }),
      ),
    );
  });

  it('uses centralized api.checkDuplicate and honors /vision/identify required_fields and recommended_shape_hint', async () => {
    (api as any).checkDuplicate = jest.fn().mockResolvedValue({
      duplicate: true,
      match: {
        id: 'dup-api-1',
        title: 'API Matched Geiger Bar',
        matched_field: 'serial_number',
        matched_value: 'G5554443',
      },
    });
    (api as any).identifyImages = jest.fn().mockResolvedValue({
      provider_used: 'mock',
      recommended_shape_hint: 'bar',
      required_fields: ['serial_number'],
      validation_warnings: [],
      duplicate_match: null,
      candidate: {
        title: 'Custom Serialized Silver Bar',
        category: 'BAR',
        serial_number: '',
      },
    });
    (api.createItem as jest.Mock).mockResolvedValue({ id: 'bar-api-ok' });

    const { getByTestId, findByTestId, queryByTestId } = await render(
      wrap(
        <ScanReviewScreen
          route={{
            params: {
              captures: { obverseUri: 'file:///front.jpg', reverseUri: 'file:///back.jpg' },
              shapeMode: 'coin',
            },
          }}
          navigation={{ navigate: jest.fn(), goBack: jest.fn(), reset: jest.fn() }}
        />,
      ),
    );

    expect(await findByTestId('geiger-serial-required-banner')).toBeTruthy();

    await fireEvent.changeText(getByTestId('serial-number-input'), 'G5554443');
    await waitFor(
      () =>
        expect((api as any).checkDuplicate).toHaveBeenCalledWith(
          expect.objectContaining({ serial_number: 'G5554443' }),
        ),
      { timeout: 2500 },
    );
    expect(await findByTestId('duplicate-serial-banner')).toBeTruthy();

    // Clear duplicate and save — verify recommended_shape_hint ('bar') is sent on uploadPhoto
    (api as any).checkDuplicate.mockResolvedValue({ duplicate: false, match: null });
    await fireEvent.changeText(getByTestId('serial-number-input'), 'G7778889');
    await waitFor(
      () =>
        expect((api as any).checkDuplicate).toHaveBeenCalledWith(
          expect.objectContaining({ serial_number: 'G7778889' }),
        ),
      { timeout: 2500 },
    );
    await fireEvent.press(getByTestId('save-to-vault-btn'));
    await waitFor(() =>
      expect(api.uploadPhoto).toHaveBeenCalledWith(
        'bar-api-ok',
        expect.any(String),
        'OBVERSE',
        true,
        'bar',
        true,
      ),
    );
    delete (api as any).checkDuplicate;
    delete (api as any).identifyImages;
  });
});
