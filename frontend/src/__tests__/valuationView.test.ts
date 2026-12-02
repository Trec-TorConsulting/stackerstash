import { describe, expect, it } from "vitest";
import {
  CONSTITUTIONAL_SILVER_PRESETS,
  DEFAULT_VALUATION_VIEW,
  SUPPORTED_CURRENCIES,
  buildJunkSilverIntake,
  calculateJunkSilver,
  findConstitutionalPreset,
  formatMoney,
  isSupportedCurrency,
  loadValuationView,
  saveValuationView,
} from "../lib/valuationView";

describe("constitutional / junk silver math", () => {
  it("uses the exact industry factors", () => {
    const factors = Object.fromEntries(CONSTITUTIONAL_SILVER_PRESETS.map((p) => [p.key, p.ozPerDollar]));
    expect(factors).toEqual({
      US_90_CIRC: 0.715,
      US_90_UNC: 0.7234,
      US_40_KENNEDY: 0.295,
      US_35_WAR_NICKEL: 0.05626,
      CA_80_SILVER: 0.6,
    });
  });

  it("converts $50 face of 90% circulated to 35.75 fine ozt with live X × Face", () => {
    const r = calculateJunkSilver(50, "US_90_CIRC", 30);
    expect(r.fineTroyOz).toBe(35.75);
    expect(r.xFace).toBe(21.45);
    expect(r.meltValueUsd).toBe(1072.5);
  });

  it("covers every preset and returns null multiples without a spot", () => {
    expect(calculateJunkSilver(100, "US_90_UNC").fineTroyOz).toBe(72.34);
    expect(calculateJunkSilver(100, "US_40_KENNEDY").fineTroyOz).toBe(29.5);
    expect(calculateJunkSilver(100, "US_35_WAR_NICKEL").fineTroyOz).toBe(5.626);
    expect(calculateJunkSilver(100, "CA_80_SILVER").fineTroyOz).toBe(60);
    const noSpot = calculateJunkSilver(10, "US_90_CIRC", null);
    expect(noSpot.xFace).toBeNull();
    expect(noSpot.meltValueUsd).toBeNull();
  });

  it("guards invalid input and unknown presets", () => {
    expect(calculateJunkSilver(Number.NaN, "US_90_CIRC", 30).fineTroyOz).toBe(0);
    expect(calculateJunkSilver(-5, "US_90_CIRC", 30).faceValue).toBe(0);
    expect(calculateJunkSilver(10, "NOPE", 30)).toEqual({
      faceValue: 10,
      fineTroyOz: 0,
      xFace: null,
      meltValueUsd: null,
    });
    expect(findConstitutionalPreset("NOPE")).toBeUndefined();
    expect(buildJunkSilverIntake(0, "US_90_CIRC")).toBeNull();
    expect(buildJunkSilverIntake(10, "NOPE")).toBeNull();
  });

  it("builds an intake preset whose fine weight matches the calculator", () => {
    const intake = buildJunkSilverIntake(50, "US_90_CIRC");
    expect(intake).not.toBeNull();
    expect(intake!.metal_type).toBe("SILVER");
    expect(intake!.weight_value).toBe("35.7500");
    expect(intake!.purity).toBe("1.000000");
    expect(intake!.title).toContain("$50.00 face");
  });
});

describe("valuation view preferences", () => {
  it("lists the 15 supported currencies", () => {
    expect(SUPPORTED_CURRENCIES).toHaveLength(15);
    expect(isSupportedCurrency("EUR")).toBe(true);
    expect(isSupportedCurrency("XXX")).toBe(false);
    expect(isSupportedCurrency(5)).toBe(false);
  });

  it("persists the preference per vault", () => {
    saveValuationView("ws-a", { currency: "EUR", mode: "LIQUIDATION" });
    saveValuationView("ws-b", { currency: "CAD", mode: "RETAIL" });
    expect(loadValuationView("ws-a")).toEqual({ currency: "EUR", mode: "LIQUIDATION" });
    expect(loadValuationView("ws-b")).toEqual({ currency: "CAD", mode: "RETAIL" });
    expect(loadValuationView("ws-c")).toEqual(DEFAULT_VALUATION_VIEW);
  });

  it("sanitizes corrupt stored values", () => {
    localStorage.setItem("stackerstash.valuationView.bad", "{not json");
    expect(loadValuationView("bad")).toEqual(DEFAULT_VALUATION_VIEW);
    localStorage.setItem(
      "stackerstash.valuationView.odd",
      JSON.stringify({ currency: "XXX", mode: "WHATEVER" })
    );
    expect(loadValuationView("odd")).toEqual(DEFAULT_VALUATION_VIEW);
  });

  it("does not throw when storage is unavailable", () => {
    const original = Storage.prototype.setItem;
    const spy = Object.getOwnPropertyDescriptor(globalThis, "localStorage");
    Object.defineProperty(globalThis, "localStorage", {
      configurable: true,
      value: {
        getItem: () => {
          throw new Error("denied");
        },
        setItem: () => {
          throw new Error("denied");
        },
      },
    });
    expect(() => saveValuationView("x", DEFAULT_VALUATION_VIEW)).not.toThrow();
    expect(loadValuationView("x")).toEqual(DEFAULT_VALUATION_VIEW);
    Object.defineProperty(globalThis, "localStorage", spy!);
    void original;
  });

  it("formats money in the selected currency", () => {
    expect(formatMoney("1234.5", "EUR")).toContain("1,234.50");
    expect(formatMoney("1234.5", "EUR")).toContain("€");
    expect(formatMoney(1000, "JPY")).toBe("¥1,000");
    expect(formatMoney("10")).toBe("$10.00");
    expect(formatMoney(null)).toBe("—");
    expect(formatMoney("abc")).toBe("—");
    expect(formatMoney("", "USD")).toBe("—");
    expect(formatMoney(5, "NOT-A-CODE")).toBe("5.00 NOT-A-CODE");
  });
});
