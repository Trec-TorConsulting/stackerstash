import { requireOptionalNativeModule } from 'expo-modules-core';

export interface NativeFrequencyPeak {
  hz: number;
  magnitude: number;
}

export interface NativeAcousticPingResult {
  sampleRate: number;
  peakFrequencies: NativeFrequencyPeak[];
  peakRms: number;
  durationMs: number;
}

export interface NativeVisionTextBlock {
  text: string;
  confidence: number;
  box: { x: number; y: number; width: number; height: number };
}

export interface NativeVisionBarcode {
  value: string;
  symbology: string;
  box: { x: number; y: number; width: number; height: number };
}

export interface NativeVisionRectangle {
  confidence: number;
  topLeft: { x: number; y: number };
  topRight: { x: number; y: number };
  bottomLeft: { x: number; y: number };
  bottomRight: { x: number; y: number };
}

export interface NativeNfcReadResult {
  url: string | null;
  text: string | null;
  records: Array<{ kind: string; value: string; locale?: string }>;
}

export interface NativeBleDevice {
  id: string;
  name: string;
  rssi: number;
}

export interface NativeSpotlightItem {
  id: string;
  title: string;
  subtitle?: string;
  keywords?: string;
  deepLink?: string;
}

export interface StackersIosNativeSpec {
  captureAcousticPing(
    durationMs: number,
    minHz: number,
    maxHz: number,
  ): Promise<NativeAcousticPingResult>;
  recognizeImageText(uri: string): Promise<NativeVisionTextBlock[]>;
  detectImageBarcodes(uri: string): Promise<NativeVisionBarcode[]>;
  detectDocumentRectangle(uri: string): Promise<NativeVisionRectangle | null>;
  liftSubjectMask(uri: string): Promise<string>;
  isNfcAvailable(): boolean;
  readNfcTag(prompt: string): Promise<NativeNfcReadResult>;
  writeNfcTagUrl(urlString: string, prompt: string): Promise<{ ok: boolean; url: string }>;
  aesGcmEncrypt(plainText: string, hexKey: string): string;
  aesGcmDecrypt(payload: string, hexKey: string): string;
  scanBleDevices(kind: 'scale' | 'printer' | 'all', timeoutMs: number): Promise<NativeBleDevice[]>;
  readBleScaleWeight(
    peripheralId: string,
    timeoutMs: number,
  ): Promise<{ rawBytes: number[]; peripheralId: string }>;
  printBleThermalLabel(
    peripheralId: string,
    base64Payload: string,
  ): Promise<{ ok: boolean; bytesWritten: number }>;
  syncWidgetSnapshot(json: string): boolean;
  clearWidgetSnapshot(): boolean;
  indexSpotlightItems(items: NativeSpotlightItem[]): Promise<number>;
  clearSpotlightIndex(): Promise<boolean>;
}

const nativeModule = requireOptionalNativeModule<StackersIosNativeSpec>('StackersIosNative');

export default nativeModule;
