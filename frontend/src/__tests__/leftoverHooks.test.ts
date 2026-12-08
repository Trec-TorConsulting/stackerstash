import { act, renderHook } from "@testing-library/react";
import { afterEach, describe, expect, it, vi } from "vitest";
import { useBleScale } from "../hooks/useBleScale";
import {
  calibrateAmbientNoise,
  extractPeaksFromFrequencyData,
  matchBestProfile,
} from "../lib/acousticPing";
import {
  decryptField,
  decoyVaultId,
  encryptField,
  exportRawKeyB64,
  generateDek,
  importRawKeyB64,
} from "../lib/vaultCrypto";

afterEach(() => {
  vi.unstubAllGlobals();
  vi.restoreAllMocks();
});

describe("useBleScale", () => {
  it("reports unsupported and manual entry when Web Bluetooth is missing", async () => {
    vi.stubGlobal("navigator", { userAgent: navigator.userAgent });
    const { result } = renderHook(() => useBleScale());
    expect(result.current.supported).toBe(false);
    await act(async () => {
      await result.current.connect();
    });
    expect(result.current.error).toMatch(/not supported/i);
    act(() => result.current.setManualWeight(31.1));
    expect(result.current.weightG).toBe(31.1);
    expect(result.current.error).toBeNull();
  });

  it("reads weight when GATT characteristics are available", async () => {
    const readValue = vi.fn().mockResolvedValue({ getUint16: () => 311 });
    vi.stubGlobal("navigator", {
      ...navigator,
      bluetooth: {
        requestDevice: vi.fn().mockResolvedValue({
          gatt: {
            connect: vi.fn().mockResolvedValue({
              getPrimaryService: vi.fn().mockResolvedValue({
                getCharacteristic: vi.fn().mockResolvedValue({ readValue }),
              }),
            }),
          },
        }),
      },
    });
    const { result } = renderHook(() => useBleScale());
    await act(async () => {
      expect(await result.current.connect()).toBe(31.1);
    });
    expect(result.current.weightG).toBe(31.1);
  });

  it("surfaces characteristic, GATT, and user-cancel errors", async () => {
    vi.stubGlobal("navigator", {
      ...navigator,
      bluetooth: {
        requestDevice: vi.fn().mockResolvedValue({
          gatt: {
            connect: vi.fn().mockResolvedValue({
              getPrimaryService: vi.fn().mockRejectedValue(new Error("no service")),
            }),
          },
        }),
      },
    });
    const charFail = renderHook(() => useBleScale());
    await act(async () => {
      await charFail.result.current.connect();
    });
    expect(charFail.result.current.error).toMatch(/characteristic unavailable/i);

    vi.stubGlobal("navigator", {
      ...navigator,
      bluetooth: {
        requestDevice: vi.fn().mockResolvedValue({
          gatt: { connect: vi.fn().mockResolvedValue(null) },
        }),
      },
    });
    const gattFail = renderHook(() => useBleScale());
    await act(async () => {
      await gattFail.result.current.connect();
    });
    expect(gattFail.result.current.error).toMatch(/GATT connect failed/i);

    vi.stubGlobal("navigator", {
      ...navigator,
      bluetooth: { requestDevice: vi.fn().mockRejectedValue(new Error("user cancelled")) },
    });
    const cancelled = renderHook(() => useBleScale());
    await act(async () => {
      await cancelled.result.current.connect();
    });
    expect(cancelled.result.current.error).toBe("user cancelled");
  });
});

describe("acousticPing branches", () => {
  it("extracts peaks from Float32Array magnitudes", () => {
    const sampleRate = 44100;
    const data = new Float32Array(2048);
    data.fill(-100);
    const binHz = sampleRate / (data.length * 2);
    const idx = Math.round(4120 / binHz);
    data[idx] = -5;
    data[idx - 1] = -20;
    data[idx + 1] = -20;
    const peaks = extractPeaksFromFrequencyData(data, sampleRate, { floor: 0.05 });
    expect(peaks.length).toBeGreaterThan(0);
  });

  it("returns no match when peaks are far from catalog", () => {
    expect(matchBestProfile([12000, 13000])).toEqual({
      profile: null,
      matched: false,
      nearestHz: null,
      deltaHz: null,
    });
  });

  it("calibrates ambient noise from an analyser", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const buf = new Uint8Array(4);
    buf.fill(128);
    const analyser = {
      frequencyBinCount: buf.length,
      getByteFrequencyData: (target: Uint8Array) => {
        target.set(buf);
      },
    } as unknown as AnalyserNode;
    const p = calibrateAmbientNoise(analyser, 32);
    await vi.advanceTimersByTimeAsync(80);
    await expect(p).resolves.toBeCloseTo(0.5, 1);
    vi.useRealTimers();
  });
});

describe("vaultCrypto helpers", () => {
  it("imports/export keys and rejects bad ciphertext", async () => {
    const key = await generateDek();
    const wrapped = await exportRawKeyB64(key);
    const reimported = await importRawKeyB64(wrapped);
    const cipher = await encryptField(reimported, "secret");
    await expect(decryptField(reimported, cipher)).resolves.toBe("secret");
    await expect(decryptField(reimported, "bad")).rejects.toThrow(/Invalid ciphertext/);
    expect(decoyVaultId("1234")).toBe("decoy:4:49");
    expect(decoyVaultId("")).toBe("decoy:0:0");
  });
});