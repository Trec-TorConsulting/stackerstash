export const CERT_VERIFICATION_URLS: Record<string, string> = {
  PCGS: "https://www.pcgs.com/cert/{cert}",
  NGC: "https://www.ngccoin.com/certlookup/{cert}/",
  PMG: "https://www.pmgnotes.com/certlookup/{cert}/",
  PCGS_BANKNOTE: "https://www.pcgs.com/banknote/cert/{cert}",
  CACG: "https://www.cacgrading.com/cert/{cert}",
  CAC: "https://www.caccoin.com/verify-cert/?cert={cert}",
  ANACS: "https://www.anacs.com/Verify/CertVerification.aspx?cert={cert}",
  ICG: "https://www.icgcoin.com/verify-coin/?cert={cert}",
  PSA: "https://www.psacard.com/cert/{cert}",
  BGS: "https://www.beckett.com/grading/card-lookup?item_type=BGS&item_id={cert}",
  CGC: "https://www.cgccards.com/certlookup/{cert}/",
  SGC: "https://www.gosgc.com/cert-code-lookup?cert={cert}",
  TAG: "https://my.taggrading.com/card/{cert}",
  GENERIC: "https://www.google.com/search?q={service}+cert+{cert}",
};

export type ParsedSlabBarcode = {
  grading_service: string | null;
  cert_number: string;
  barcode_format:
    | "URL"
    | "URL_OPAQUE"
    | "NGC_CODE128"
    | "PCGS_COMPOSITE"
    | "HYPHENATED_NGC_PMG"
    | "TAG_ALNUM"
    | "NUMERIC_6"
    | "NUMERIC_AMBIGUOUS";
  candidate_services: string[];
  verification_url: string;
  grade?: string;
};

const HYPHENATED_CANDIDATES = ["NGC", "PMG"];
const NUMERIC_6_CANDIDATES = ["ANACS", "ICG"];
const NUMERIC_AMBIGUOUS_CANDIDATES = [
  "PCGS",
  "PSA",
  "CACG",
  "ANACS",
  "ICG",
  "BGS",
  "CGC",
  "SGC",
];

const URL_RULES: ReadonlyArray<readonly [string, RegExp]> = [
  ["PCGS_BANKNOTE", /pcgs\.com\/banknote\/cert\/([A-Za-z0-9-]+)/i],
  ["PCGS", /pcgs\.com\/cert\/(\d{7,9})/i],
  ["NGC", /ngccoin\.com\/certlookup\/(\d{6,8}(?:-\d{3})?)/i],
  ["PMG", /pmgnotes\.com\/certlookup\/(\d{6,8}(?:-\d{3})?)/i],
  ["CACG", /cacgrading\.com\/cert\/(\d{7,10})/i],
  ["CAC", /caccoin\.com\/verify-cert\/\?cert=(\d{7,10})/i],
  ["ANACS", /anacs\.com\/Verify\/CertVerification\.aspx\?cert=(\d{6,8})/i],
  ["ICG", /icgcoin\.com\/verify-coin\/\?cert=(\d{6,10})/i],
  ["PSA", /psacard\.com\/cert\/(\d{7,10})/i],
  ["BGS", /beckett\.com\/grading\/card-lookup\?[^#]*item_id=(\d{7,10})/i],
  ["CGC", /cgccards\.com\/certlookup\/(\d{7,10})/i],
  ["SGC", /gosgc\.com\/cert-code-lookup\?cert=(\d{7,10})/i],
  ["TAG", /taggrading\.com\/card\/([A-Za-z0-9]{4,10})/i],
];

export function buildCertVerificationUrl(service: string, certNumber: string): string {
  const svc = (service || "").trim().toUpperCase();
  const cert = (certNumber || "").trim().replace(/[^A-Za-z0-9-]/g, "");
  if (!cert) return "";
  const tmpl = CERT_VERIFICATION_URLS[svc] || CERT_VERIFICATION_URLS.GENERIC;
  return tmpl
    .replace("{cert}", encodeURIComponent(cert))
    .replace("{service}", encodeURIComponent(svc || "collectible"));
}

function disambiguate(candidates: string[], contextHint: string): string | null {
  const hint = (contextHint || "").trim().toUpperCase();
  if (!hint) return null;
  if (candidates === HYPHENATED_CANDIDATES) {
    if (/(PMG|BANKNOTE|PAPER|CURRENCY|NOTE)/.test(hint)) return "PMG";
    if (/(NGC|COIN)/.test(hint)) return "NGC";
    return null;
  }
  for (const svc of candidates) {
    if (new RegExp(`\\b${svc}\\b`).test(hint)) return svc;
  }
  return null;
}

const NGC_OPAQUE_URL_RE =
  /^https?:\/\/(?:www\.)?ngccoin\.com\/certlookup\/(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{10,24}\/?(?:[?#].*)?$/i;
const NGC_CODE128_20_RE = /^\d{20}$/;
const NGC_CONTEXT_RE = /(?:\b[CL]?NGC\b|NGCCOIN|NUMISMATIC\s+GUARANTY)/i;

export function parseSlabBarcode(
  rawCode: string,
  contextHint = ""
): ParsedSlabBarcode | null {
  const clean = (rawCode || "").trim();
  if (!clean) return null;

  // 1. Exact verification URLs across all 13 services.
  for (const [service, pattern] of URL_RULES) {
    const match = clean.match(pattern);
    if (match) {
      return {
        grading_service: service,
        cert_number: match[1],
        barcode_format: "URL",
        candidate_services: [service],
        verification_url: buildCertVerificationUrl(service, match[1]),
      };
    }
  }

  // 1b. NGC Gen 6+ reverse opaque alphanumeric QR URL.
  if (NGC_OPAQUE_URL_RE.test(clean)) {
    return {
      grading_service: "NGC",
      cert_number: "",
      barcode_format: "URL_OPAQUE",
      candidate_services: ["NGC"],
      verification_url: clean,
    };
  }

  // 1c. NGC 20-digit Code 128 barcode (only when NGC context is present).
  if (NGC_CODE128_20_RE.test(clean) && NGC_CONTEXT_RE.test(contextHint || "")) {
    const invoice = clean.slice(10, 17).replace(/^0+/, "");
    const line = clean.slice(17, 20);
    if (invoice.length >= 6 && Number.parseInt(line, 10) > 0) {
      const cert = `${invoice}-${line}`;
      return {
        grading_service: "NGC",
        cert_number: cert,
        barcode_format: "NGC_CODE128",
        candidate_services: ["NGC"],
        verification_url: buildCertVerificationUrl("NGC", cert),
      };
    }
  }

  // 2. PCGS composite format: e.g. 12345678.65/87654321
  const pcgsMatch = clean.match(/^(\d{3,8})\.(\d{1,2})\/(\d{7,9})$/);
  if (pcgsMatch) {
    return {
      grading_service: "PCGS",
      cert_number: pcgsMatch[3],
      barcode_format: "PCGS_COMPOSITE",
      candidate_services: ["PCGS"],
      verification_url: buildCertVerificationUrl("PCGS", pcgsMatch[3]),
      grade: pcgsMatch[2],
    };
  }

  // 3. Literal hyphenated NGC / PMG format (hyphen REQUIRED).
  const hyphenMatch = clean.match(/\b(\d{6,8}-\d{3})\b/);
  if (hyphenMatch) {
    const resolved = disambiguate(HYPHENATED_CANDIDATES, contextHint);
    return {
      grading_service: resolved,
      cert_number: hyphenMatch[1],
      barcode_format: "HYPHENATED_NGC_PMG",
      candidate_services: resolved ? [resolved] : [...HYPHENATED_CANDIDATES],
      verification_url: resolved ? buildCertVerificationUrl(resolved, hyphenMatch[1]) : "",
    };
  }

  // 4. TAG alphanumeric format (7-10 chars containing at least one letter).
  if (/^(?=[A-Za-z0-9]*[A-Za-z])[A-Za-z0-9]{7,10}$/.test(clean)) {
    const cert = clean.toUpperCase();
    return {
      grading_service: "TAG",
      cert_number: cert,
      barcode_format: "TAG_ALNUM",
      candidate_services: ["TAG"],
      verification_url: buildCertVerificationUrl("TAG", cert),
    };
  }

  // 5. Plain 6-digit numeric cert (ANACS Soapbox / ICG).
  if (/^\d{6}$/.test(clean)) {
    const resolved = disambiguate(NUMERIC_6_CANDIDATES, contextHint);
    return {
      grading_service: resolved,
      cert_number: clean,
      barcode_format: "NUMERIC_6",
      candidate_services: resolved ? [resolved] : [...NUMERIC_6_CANDIDATES],
      verification_url: resolved ? buildCertVerificationUrl(resolved, clean) : "",
    };
  }

  // 6. Plain 7-10 digit numeric barcode (ambiguous — never assume PSA).
  const numMatch = clean.match(/\b(\d{7,10})\b/);
  if (numMatch) {
    const resolved = disambiguate(NUMERIC_AMBIGUOUS_CANDIDATES, contextHint);
    return {
      grading_service: resolved,
      cert_number: numMatch[1],
      barcode_format: "NUMERIC_AMBIGUOUS",
      candidate_services: resolved ? [resolved] : [...NUMERIC_AMBIGUOUS_CANDIDATES],
      verification_url: resolved ? buildCertVerificationUrl(resolved, numMatch[1]) : "",
    };
  }

  return null;
}
