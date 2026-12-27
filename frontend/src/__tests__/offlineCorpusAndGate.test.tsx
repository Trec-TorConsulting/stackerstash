import { describe, expect, it } from "vitest";
import {
  OFFLINE_CORPUS_DB_NAME,
  applyCorpusDeltaRows,
  runLocalReferenceCascade,
} from "../lib/offlineReferenceCascade";

describe("Offline Corpus & Invalid BULLION Category Fix (Web)", () => {
  it("never returns invalid category BULLION from fractional/bullion cascade", () => {
    const res = runLocalReferenceCascade(
      "VALCAMBI 1 GRAIN GOLD BAR",
      {
        version: "test",
        chunks: {
          fractional_cards: [
            {
              brand_or_issuer: "VALCAMBI",
              labeled_weight: "1",
              unit_type: "grain bar",
              metal: "GOLD",
              exact_troy_oz: "0.0020833",
              exact_grams: "0.0648",
              ocr_keywords: "VALCAMBI;GRAIN;GOLD;BAR",
            },
          ],
        },
      },
    );
    expect(res.matched).toBe(true);
    expect(res.candidate?.category).not.toBe("BULLION");
    expect(["BAR", "ROUND", "COIN"]).toContain(res.candidate?.category);
  });

  it("isolates public corpus DB name from user vault offline DB and applies delta patches", () => {
    expect(OFFLINE_CORPUS_DB_NAME).toBe("stackerstash-offline-corpus");
    expect(OFFLINE_CORPUS_DB_NAME).not.toBe("stackerstash-offline");
    const patched = applyCorpusDeltaRows(
      [
        { id: "1", name: "1921 Morgan" },
        { id: "2", name: "1922 Peace" },
      ],
      [
        { id: "1", name: "1921-D Morgan" },
        { id: "3", name: "1923 Peace" },
      ],
      ["2"],
    );
    expect(patched).toEqual([
      { id: "1", name: "1921-D Morgan" },
      { id: "3", name: "1923 Peace" },
    ]);
  });
});
