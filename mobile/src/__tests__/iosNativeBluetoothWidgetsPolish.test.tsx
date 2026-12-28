import { ActionSheetIOS, Platform } from 'react-native';
import AsyncStorage from '@react-native-async-storage/async-storage';
import * as StoreReview from 'expo-store-review';
import * as NativeMod from 'stackers-ios-native';
import {
  buildThermalLabelTspl,
  isBleAvailable,
  parseBleWeightBytes,
  printBleLabel,
  readBleScaleGrams,
  scanBleDevices,
} from '../services/nativeBluetooth';
import {
  buildWidgetSnapshot,
  clearSpotlightIndex,
  clearWidgetSnapshot,
  indexVaultItemsInSpotlight,
  syncPortfolioWidgetSnapshot,
} from '../services/nativeSpotlightAndWidgets';
import { recordSuccessfulScanSave, REVIEW_COOLDOWN_MS } from '../services/storeReview';
import { showVaultItemQuickActions } from '../components/VaultItemActions';

const capabilitiesPlugin = require('../../plugins/withStackersIosCapabilities');

describe('iOS Native Bluetooth, Widgets, Spotlight, Review & Capabilities Plugin', () => {
  beforeEach(async () => {
    jest.clearAllMocks();
    await AsyncStorage.clear();
    (NativeMod as any).default = null;
  });

  it('parses BLE ASCII gram/ozt weights and SIG 0x2A9D payloads', () => {
    expect(parseBleWeightBytes(Array.from('31.10g\r\n').map((c) => c.charCodeAt(0)))).toBe(31.1);
    expect(parseBleWeightBytes(Array.from('1.00ozt').map((c) => c.charCodeAt(0)))).toBeCloseTo(31.1, 1);
    expect(parseBleWeightBytes(Array.from('1.00oz').map((c) => c.charCodeAt(0)))).toBeCloseTo(28.35, 2);
    // SIG metric: flags=0x00, raw=6 -> 6 * 0.005kg = 30g
    expect(parseBleWeightBytes([0x00, 6, 0])).toBe(30);
    // SIG imperial: flags=0x01, raw=10 -> 0.1lb * 453.592 = 45.36g
    expect(parseBleWeightBytes([0x01, 10, 0])).toBeCloseTo(45.36, 2);
    // Unrecognized short non-numeric payload
    expect(parseBleWeightBytes([0x41, 0x42])).toBeNull();
    expect(parseBleWeightBytes([])).toBeNull();
  });

  it('builds valid TSPL thermal label commands and sends via BLE', async () => {
    const tspl = buildThermalLabelTspl({
      title: '1921 "Morgan" Dollar',
      subtitle: 'COIN · SILVER · MS65',
      barcode: '48291045',
      price: '$125.00',
    });
    expect(tspl).toContain('SIZE 50 mm, 25 mm');
    expect(tspl).toContain('BARCODE 16,102,"128"');
    expect(tspl).toContain('PRINT 1,1');

    expect(isBleAvailable()).toBe(false);
    await expect(scanBleDevices('scale')).rejects.toThrow(/iOS hardware/i);
    await expect(readBleScaleGrams('p-1')).rejects.toThrow(/unavailable/i);
    await expect(printBleLabel('p-1', { title: 'Test' })).rejects.toThrow(/unavailable/i);

    (NativeMod as any).default = {
      scanBleDevices: jest.fn(async () => [{ id: 'p-1', name: 'LabelPrinter', rssi: -60 }]),
      readBleScaleWeight: jest.fn(async () => ({
        rawBytes: Array.from('26.73g').map((c) => c.charCodeAt(0)),
        peripheralId: 'p-1',
      })),
      printBleThermalLabel: jest.fn(async () => ({ ok: true, bytesWritten: 128 })),
    };

    expect(isBleAvailable()).toBe(true);
    expect((await scanBleDevices('printer'))[0].id).toBe('p-1');
    expect(await readBleScaleGrams('p-1')).toBe(26.73);
    expect(await printBleLabel('p-1', { title: 'Gold Eagle', barcode: '123456' })).toEqual({
      ok: true,
      bytesWritten: 128,
    });
  });

  it('builds & syncs WidgetKit snapshot and indexes/clears CoreSpotlight', async () => {
    const summary: any = {
      total_market_value: '12500.00',
      total_melt_value: '9800.00',
      total_items: 42,
      spot_prices: { GOLD: '2700.00', SILVER: '30.00' },
    };
    const snap = buildWidgetSnapshot(summary, 'usd', false);
    expect(snap.gsr).toBe('90.0');
    expect(snap.currency).toBe('USD');
    expect(snap.goldSpot).toBe('$2700.00');

    expect(syncPortfolioWidgetSnapshot(summary)).toBe(false);

    (NativeMod as any).default = {
      syncWidgetSnapshot: jest.fn(() => true),
      clearWidgetSnapshot: jest.fn(() => true),
      indexSpotlightItems: jest.fn(async (items: any[]) => items.length),
      clearSpotlightIndex: jest.fn(async () => true),
    };

    expect(syncPortfolioWidgetSnapshot(summary, 'USD', false)).toBe(true);
    expect((NativeMod as any).default.syncWidgetSnapshot).toHaveBeenCalled();

    const count = await indexVaultItemsInSpotlight([
      { id: 'item-1', title: '1921 Morgan Dollar', category: 'COIN', metal_type: 'SILVER' } as any,
    ]);
    expect(count).toBe(1);
    clearWidgetSnapshot();
    await clearSpotlightIndex();
    expect((NativeMod as any).default.clearWidgetSnapshot).toHaveBeenCalled();
    expect((NativeMod as any).default.clearSpotlightIndex).toHaveBeenCalled();
  });

  it('gates StoreReview prompts by save threshold and 90-day cooldown', async () => {
    const t0 = 1_700_000_000_000;
    expect(await recordSuccessfulScanSave(t0)).toBe(false);
    expect(await recordSuccessfulScanSave(t0 + 1000)).toBe(false);
    expect(await recordSuccessfulScanSave(t0 + 2000)).toBe(true);
    expect(StoreReview.requestReview).toHaveBeenCalledTimes(1);

    // Within cooldown -> suppressed
    expect(await recordSuccessfulScanSave(t0 + 3000)).toBe(false);
    expect(StoreReview.requestReview).toHaveBeenCalledTimes(1);

    // After 90 days -> allowed again
    expect(await recordSuccessfulScanSave(t0 + REVIEW_COOLDOWN_MS + 5000)).toBe(true);
    expect(StoreReview.requestReview).toHaveBeenCalledTimes(2);
  });

  it('opens ActionSheetIOS quick actions on iOS vault item long-press', () => {
    const origOS = Platform.OS;
    Object.defineProperty(Platform, 'OS', { value: 'ios', configurable: true });
    const spy = jest.spyOn(ActionSheetIOS, 'showActionSheetWithOptions').mockImplementation((_opts, cb) => {
      cb(1);
    });
    const onViewDetails = jest.fn();
    showVaultItemQuickActions({ id: 'i1', title: 'Silver Eagle' } as any, { onViewDetails });
    expect(spy).toHaveBeenCalled();
    expect(onViewDetails).toHaveBeenCalledWith({ id: 'i1', title: 'Silver Eagle' });
    Object.defineProperty(Platform, 'OS', { value: origOS, configurable: true });
    spy.mockRestore();
  });

  it('exports synchronized iOS capability descriptions and gates paid entitlements by env', () => {
    expect(capabilitiesPlugin.APP_GROUP_ID).toBe('group.com.stackerstash.mobile');
    expect(capabilitiesPlugin.ASSOCIATED_DOMAINS).toEqual(
      expect.arrayContaining(['applinks:stackerstash.com', 'webcredentials:stackerstash.com']),
    );
    expect(capabilitiesPlugin.USAGE_DESCRIPTIONS.NSMicrophoneUsageDescription).toBeTruthy();
    expect(capabilitiesPlugin.USAGE_DESCRIPTIONS.NFCReaderUsageDescription).toBeTruthy();
    expect(capabilitiesPlugin.USAGE_DESCRIPTIONS.NSBluetoothAlwaysUsageDescription).toBeTruthy();
    expect(capabilitiesPlugin.USAGE_DESCRIPTIONS.NSMotionUsageDescription).toBeTruthy();
    expect(capabilitiesPlugin.PAID_ENTITLEMENTS['com.apple.developer.applesignin']).toEqual(['Default']);
    expect(capabilitiesPlugin.PAID_ENTITLEMENTS['com.apple.developer.nfc.readersession.formats']).toEqual(['NDEF']);
    expect(capabilitiesPlugin.PAID_ENTITLEMENTS['com.apple.security.application-groups']).toEqual([
      'group.com.stackerstash.mobile',
    ]);
  });
});
