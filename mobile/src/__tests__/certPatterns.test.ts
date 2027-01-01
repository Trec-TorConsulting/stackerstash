import { buildCertVerificationUrl, parseSlabBarcode } from "../lib/certPatterns";

describe("mobile certPatterns (13-grader disambiguation)", () => {
  it("builds verification URLs and handles empty certs", () => {
    expect(buildCertVerificationUrl("PCGS", "12345678")).toBe(
      "https://www.pcgs.com/cert/12345678"
    );
    expect(buildCertVerificationUrl("PMG", "1234567-001")).toBe(
      "https://www.pmgnotes.com/certlookup/1234567-001/"
    );
    expect(buildCertVerificationUrl("PCGS", "")).toBe("");
  });

  it("disambiguates URL, composite, hyphenated, TAG, 6-digit, and plain numeric barcodes", () => {
    expect(parseSlabBarcode("7226.64/12345678")?.grading_service).toBe("PCGS");
    expect(parseSlabBarcode("https://www.ngccoin.com/certlookup/1234567-001/")?.grading_service).toBe("NGC");
    expect(parseSlabBarcode("N1234567")?.grading_service).toBe("TAG");
    expect(parseSlabBarcode("POURIBUS")).toBeNull();
    expect(parseSlabBarcode("TITANIUM")).toBeNull();

    const hyp = parseSlabBarcode("1234567-001");
    expect(hyp?.grading_service).toBeNull();
    expect(hyp?.candidate_services).toEqual(["NGC", "PMG"]);
    expect(parseSlabBarcode("1234567-001", "PMG banknote")?.grading_service).toBe("PMG");

    const six = parseSlabBarcode("123456");
    expect(six?.grading_service).toBeNull();
    expect(six?.barcode_format).toBe("NUMERIC_6");
    expect(six?.candidate_services).toEqual(["ANACS", "ICG"]);

    const ambig = parseSlabBarcode("12345678");
    expect(ambig?.grading_service).toBeNull();
    expect(ambig?.barcode_format).toBe("NUMERIC_AMBIGUOUS");
    expect(ambig?.candidate_services).toContain("PCGS");
    expect(ambig?.candidate_services).toContain("PSA");

    expect(parseSlabBarcode("1234567001")?.barcode_format).toBe("NUMERIC_AMBIGUOUS");
    expect(parseSlabBarcode("83478470008166626027")).toBeNull();
    expect(parseSlabBarcode("83478470008166626027", "NGC coin")).toEqual({
      grading_service: "NGC",
      cert_number: "8166626-027",
      barcode_format: "NGC_CODE128",
      candidate_services: ["NGC"],
      verification_url: "https://www.ngccoin.com/certlookup/8166626-027/",
    });
    expect(parseSlabBarcode("https://www.ngccoin.com/certlookup/G47234NRJ8DCMRXD")).toEqual({
      grading_service: "NGC",
      cert_number: "",
      barcode_format: "URL_OPAQUE",
      candidate_services: ["NGC"],
      verification_url: "https://www.ngccoin.com/certlookup/G47234NRJ8DCMRXD",
    });
    expect(parseSlabBarcode("")).toBeNull();
  });
});
