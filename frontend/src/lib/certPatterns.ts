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

export function buildCertVerificationUrl(service: string, certNumber: string): string {
  const svc = (service || "").trim().toUpperCase();
  const cert = (certNumber || "").trim().replace(/[^A-Za-z0-9-]/g, "");
  if (!cert) return "";
  const tmpl = CERT_VERIFICATION_URLS[svc] || CERT_VERIFICATION_URLS.GENERIC;
  return tmpl
    .replace("{cert}", encodeURIComponent(cert))
    .replace("{service}", encodeURIComponent(svc || "collectible"));
}

export function parseSlabBarcode(
  rawCode: string
): { grading_service: string; cert_number: string; grade?: string } | null {
  const clean = (rawCode || "").trim();
  if (!clean) return null;

  // 0. Embedded URL QR codes (PCGS, NGC, PMG, PSA, CGC, TAG)
  const tagUrlMatch = clean.match(/taggrading\.com\/card\/([A-Za-z0-9-]+)/i);
  if (tagUrlMatch) {
    return { grading_service: "TAG", cert_number: tagUrlMatch[1] };
  }
  const pcgsBanknoteUrlMatch = clean.match(/pcgs\.com\/banknote\/cert\/([A-Za-z0-9-]+)/i);
  if (pcgsBanknoteUrlMatch) {
    return { grading_service: "PCGS_BANKNOTE", cert_number: pcgsBanknoteUrlMatch[1] };
  }
  const pcgsUrlMatch = clean.match(/pcgs\.com\/cert\/(\d+)/i);
  if (pcgsUrlMatch) {
    return { grading_service: "PCGS", cert_number: pcgsUrlMatch[1] };
  }
  const psaUrlMatch = clean.match(/psacard\.com\/cert\/(\d+)/i);
  if (psaUrlMatch) {
    return { grading_service: "PSA", cert_number: psaUrlMatch[1] };
  }
  const ngcUrlMatch = clean.match(/ngccoin\.com\/certlookup\/(\d{7,8}-\d{3})/i);
  if (ngcUrlMatch) {
    return { grading_service: "NGC", cert_number: ngcUrlMatch[1] };
  }

  // 1. PCGS 2D / 1D format: e.g. 12345678.65/87654321
  const pcgsMatch = clean.match(/^(\d+)\.(\d+)\/(\d+)$/);
  if (pcgsMatch) {
    return {
      grading_service: "PCGS",
      cert_number: pcgsMatch[3],
      grade: pcgsMatch[2],
    };
  }

  // 2. NGC / PMG hyphenated format: e.g. 1234567-001
  const ngcMatch = clean.match(/^(\d{7,8})-?(\d{3})$/);
  if (ngcMatch) {
    return {
      grading_service: "NGC",
      cert_number: `${ngcMatch[1]}-${ngcMatch[2]}`,
    };
  }

  // 3. PSA / 7-10 digit numeric barcode
  const psaMatch = clean.match(/^(\d{7,10})$/);
  if (psaMatch) {
    return {
      grading_service: "PSA",
      cert_number: psaMatch[1],
    };
  }

  return null;
}
