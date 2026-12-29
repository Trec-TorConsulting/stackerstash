import { describe, expect, it } from "vitest";
import { ALLOY_SG, COIN_PING_PROFILES, checkDimensions, matchResonance } from "../data/coinPingProfiles";
import {
  extractPeaksFromFrequencyData,
  matchBestProfile,
  syntheticFrequencyBuffer,
} from "../lib/acousticPing";
import { decryptField, encryptField, generateDek } from "../lib/vaultCrypto";

describe("acoustic ping FFT matcher", () => {
  it("extracts synthetic sine-sum peaks and does not match unsourced profiles", () => {
    const sampleRate = 44100;
    const buf = syntheticFrequencyBuffer([4680, 6650], sampleRate);
    const peaks = extractPeaksFromFrequencyData(buf, sampleRate, { floor: 0.05 });
    expect(peaks.length).toBeGreaterThan(0);
    expect(Math.abs(peaks[0].hz - 4680)).toBeLessThan(30);
    const best = matchBestProfile(peaks.map((p) => p.hz));
    expect(best.matched).toBe(false);
    expect(best.profile).toBeNull();
  });
});

describe("specific gravity calculator", () => {
  it("accepts .999 Ag within tolerance", () => {
    const ase = COIN_PING_PROFILES.find((p) => p.code === "ASE")!;
    const dry = 31.103;
    const expectedSg = ALLOY_SG.Ag999;
    const wet = dry - dry / expectedSg;
    const result = checkDimensions(ase, {
      weightG: 31.103,
      dryG: dry,
      wetG: wet,
      sgMethod: "SUSPENDED_WEIGHT",
    });
    expect(result.sgOk).toBe(true);
    expect(result.allOk).toBe(true);
  });

  it("accepts .9999 Au and flags out-of-tolerance SG", () => {
    const buffalo = COIN_PING_PROFILES.find((p) => p.code === "BUFFALO")!;
    const dry = 31.103;
    const wetOk = dry - dry / ALLOY_SG.Au9999;
    expect(
      checkDimensions(buffalo, { dryG: dry, wetG: wetOk, sgMethod: "SUSPENDED_WEIGHT" }).sgOk
    ).toBe(true);
    const wetBad = dry - dry / 8.9;
    expect(
      checkDimensions(buffalo, { dryG: dry, wetG: wetBad, sgMethod: "SUSPENDED_WEIGHT" }).sgOk
    ).toBe(false);
  });

  it("matchResonance gates on measured profiles and respects tolerance window", () => {
    const ase = COIN_PING_PROFILES.find((p) => p.code === "ASE")!;
    expect(matchResonance([4685], ase).matched).toBe(false);
    const measuredAse = {
      ...ase,
      targetHz: 4680,
      f1Hz: 4680,
      tolerancePct: 2.5,
      toleranceHz: 117,
      measurementSource: "Test Lab",
    };
    expect(matchResonance([4685], measuredAse).matched).toBe(true);
    expect(matchResonance([5500], measuredAse).matched).toBe(false);
  });
});

describe("vault crypto AES-GCM", () => {
  it("round-trips sensitive field ciphertext", async () => {
    const key = await generateDek();
    const cipher = await encryptField(key, "safe-combination");
    expect(cipher).toContain(".");
    await expect(decryptField(key, cipher)).resolves.toBe("safe-combination");
  });
});
