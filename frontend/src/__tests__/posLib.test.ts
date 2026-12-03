import { describe, expect, it } from "vitest";
import { decodeCost, encodeCost, normalizeCipher } from "../lib/posCipher";
import {
  LABEL_SIZES,
  dimsDots,
  prepareFields,
  renderPrintHtml,
  renderZpl,
  sanitize,
  type LabelSize,
} from "../lib/posLabels";
import { centsToString, divRoundHalfUp, formatUsd, parseCents, parseScaled } from "../lib/posMoney";
import { renderReceiptHtml } from "../lib/posReceipt";
import { computeSale, computeTax, ruleForState, type StateTaxRule } from "../lib/posTax";
import goldenZpl from "./fixtures/posGoldenZpl.json";
import taxVectors from "./fixtures/posTaxVectors.json";

describe("posMoney", () => {
  it("parses and formats integer cents with half-up rounding", () => {
    expect(parseCents("10.005")).toBe(1001);
    expect(parseCents("10.004")).toBe(1000);
    expect(parseCents(".5")).toBe(50);
    expect(parseCents("-1.25")).toBe(-125);
    expect(parseCents(7)).toBe(700);
    expect(parseCents("12.")).toBe(1200);
    expect(() => parseCents("abc")).toThrow("Invalid money");
    expect(() => parseCents("")).toThrow("Invalid money");
    expect(() => parseCents(null)).toThrow("Invalid money");
    expect(centsToString(-125)).toBe("-1.25");
    expect(centsToString(5)).toBe("0.05");
  });

  it("formats USD with grouping and blank for empty", () => {
    expect(formatUsd("1234567.5")).toBe("$1,234,567.50");
    expect(formatUsd("-12")).toBe("-$12.00");
    expect(formatUsd(null)).toBe("");
    expect(formatUsd(undefined)).toBe("");
    expect(formatUsd("")).toBe("");
  });

  it("rounds division and scaled parses half-up", () => {
    expect(divRoundHalfUp(5, 2)).toBe(3);
    expect(divRoundHalfUp(4, 3)).toBe(1);
    expect(parseScaled("8.25", 4)).toBe(82500);
    expect(parseScaled("8.88885", 4)).toBe(88889);
    expect(parseScaled(".5", 2)).toBe(50);
    expect(parseScaled(3, 2)).toBe(300);
    expect(() => parseScaled("x", 2)).toThrow("Invalid number");
    expect(() => parseScaled("", 2)).toThrow("Invalid number");
  });
});

describe("posCipher", () => {
  it("encodes with the BLACKHORSE mapping", () => {
    expect(encodeCost("145.00", "BLACKHORSE")).toBe("BCK");
    expect(encodeCost("145.25", "blackhorse")).toBe("BCK.LK");
    expect(encodeCost(0, "BLACKHORSE")).toBe("E");
    expect(encodeCost("", "BLACKHORSE")).toBe("");
    expect(encodeCost(null, "BLACKHORSE")).toBe("");
    expect(encodeCost(undefined, "BLACKHORSE")).toBe("");
  });

  it("round-trips and rejects bad input", () => {
    expect(decodeCost("BCK", "BLACKHORSE")).toBe("145.00");
    expect(decodeCost("bck.lk", "BLACKHORSE")).toBe("145.25");
    expect(() => decodeCost("BCZ", "BLACKHORSE")).toThrow("outside the cipher");
    expect(() => decodeCost("", "BLACKHORSE")).toThrow("Malformed");
    expect(() => decodeCost("BCK.L", "BLACKHORSE")).toThrow("Malformed");
    expect(() => encodeCost("-1", "BLACKHORSE")).toThrow(">= 0");
    expect(() => normalizeCipher("SHORT")).toThrow("exactly 10");
    expect(() => normalizeCipher("BLACKHORS1")).toThrow("only contain letters");
    expect(() => normalizeCipher("AAAAAAAAAB")).toThrow("unique");
    expect(() => normalizeCipher(undefined as unknown as string)).toThrow("exactly 10");
  });
});

describe("posTax parity with the backend engine", () => {
  const sampleRule = (v: unknown) => v as StateTaxRule | null;
  it.each(taxVectors.map((v, i) => [i, v] as const))("vector %i", (_i, v) => {
    const res = computeTax(v.lines, {
      rule: sampleRule(v.rule),
      localRatePct: v.pct,
      tradeInCredit: v.credit,
      resaleExempt: v.resale,
    });
    expect(res.taxableCents).toBe(v.taxable);
    expect(res.taxCents).toBe(v.tax);
    expect(res.exemptReason).toBe(v.reason);
  });

  it("computes totals with a card-only surcharge and trade-in", () => {
    const rule: StateTaxRule = {
      state_code: "IL",
      is_fully_exempt: false,
      min_threshold_usd: "0",
      applies_to_bullion: true,
      applies_to_numismatics: true,
      applies_to_currency: true,
    };
    const sale = computeSale([{ tax_class: "NUMISMATIC", amount: "100.00" }], {
      rule,
      localRatePct: "6.25",
      tradeInCredit: "20.00",
      cardAmount: "85.00",
      surchargePct: "3",
    });
    expect(sale.tradeInCents).toBe(2000);
    expect(sale.taxCents).toBe(500);
    expect(sale.surchargeCents).toBe(255);
    expect(sale.totalCents).toBe(10000 - 2000 + 500 + 255);
    const plain = computeSale([{ tax_class: "OTHER", amount: 5 }], { rule: null, localRatePct: 0 });
    expect(plain.totalCents).toBe(500);
    expect(plain.surchargeCents).toBe(0);
  });

  it("looks up rules by state", () => {
    const rules = [{ state_code: "TX" } as StateTaxRule];
    expect(ruleForState(rules, "tx")?.state_code).toBe("TX");
    expect(ruleForState(rules, "ZZ")).toBeNull();
    expect(ruleForState(rules, null)).toBeNull();
  });
});

describe("posLabels", () => {
  const items = [
    {
      sku: "SKU-1",
      title: "1921-D Morgan Dollar",
      grading_service: "PCGS",
      grade: "MS63",
      cert_number: "12345",
      asking_price: "1234.5",
      cost: "145.25",
    },
    { sku: "SKU-2", title: "Silver ^Eagle~", asking_price: "40" },
  ];

  it.each(["SLAB", "FLIP", "TRAY"] as LabelSize[])("matches the backend ZPL byte-for-byte (%s)", (size) => {
    expect(renderZpl(size, items, { cipher: "BLACKHORSE", copies: 2 })).toBe(
      (goldenZpl as Record<string, string>)[size]
    );
  });

  it("clamps copies, supports pre-encoded cost codes and sizes", () => {
    expect(dimsDots("SLAB")).toEqual([305, 102]);
    expect(() => dimsDots("NOPE" as LabelSize)).toThrow("Unknown label size");
    expect(renderZpl("SLAB", [{ sku: "A", title: "t", costCode: "XYZ" }], { copies: 500 })).toContain("^PQ99");
    expect(renderZpl("SLAB", [{ sku: "A", title: "t" }], { copies: 0 })).toContain("^PQ1");
    expect(renderZpl("SLAB", [{ sku: "A", title: "t" }])).not.toContain("^FD$");
    expect(Object.keys(LABEL_SIZES)).toHaveLength(3);
    expect(sanitize(null)).toBe("");
    const fields = prepareFields({ sku: "A", title: "t", grading_service: "NONE", cost: 5 }, null);
    expect(fields.cost).toBe("");
    expect(fields.grade).toBe("");
  });

  it("renders an escaped print-ready HTML fallback", () => {
    const html = renderPrintHtml("TRAY", [{ sku: "A<b>", title: "T & Co", cost: "145" }], { cipher: "BLACKHORSE", copies: 2 });
    expect(html).toContain("size:2.25in 1.25in");
    expect(html.match(/class="label"/g)).toHaveLength(2);
    expect(html).toContain("A&lt;b&gt;");
    expect(html).toContain("T &amp; Co");
    expect(html).toContain("BCK");
    expect(renderPrintHtml("SLAB", [{ sku: "A", title: "t" }])).toContain("class=\"label\"");
  });
});

describe("posReceipt", () => {
  const base = {
    shopName: "Joe's <Coins>",
    footer: "Thanks!",
    stateCode: "TX",
    staffName: "Sam",
    lines: [
      { description: "Morgan", quantity: 2, lineTotal: "100.00" },
      { description: "Eagle", quantity: 1, lineTotal: "40.00" },
    ],
    subtotal: "140.00",
    tradeIn: "10.00",
    tax: "8.00",
    surcharge: "3.00",
    total: "141.00",
    tenders: [{ method: "CARD", amount: "141.00" }],
    createdAt: "2026-12-03T10:00:00Z",
  };
  it("renders every optional row and escapes content", () => {
    const html = renderReceiptHtml(base);
    expect(html).toContain("Joe&#39;s &lt;Coins&gt;");
    expect(html).toContain("2 x Morgan");
    expect(html).toContain("Trade-in credit");
    expect(html).toContain("Card surcharge");
    expect(html).toContain("Served by Sam");
    expect(html).toContain("Thanks!");
    expect(html).toContain("Sales tax (TX)");
    expect(html).toContain("Card");
  });
  it("omits optional rows", () => {
    const html = renderReceiptHtml({ ...base, shopName: "", footer: "", staffName: "", stateCode: "", tradeIn: "0", surcharge: "0" });
    expect(html).not.toContain("Trade-in");
    expect(html).not.toContain("surcharge");
    expect(html).not.toContain("Served by");
    expect(html).toContain("<h3>Receipt</h3>");
    expect(html).toContain("Sales tax</td>");
  });
});
