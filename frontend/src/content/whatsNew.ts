export const WHATS_NEW_VERSION = "0.21.0";

export interface WhatsNewEntry {
  title: string;
  description: string;
}

export const WHATS_NEW_ENTRIES: WhatsNewEntry[] = [
  {
    title: "API-First Scan & Cross-Platform Parity",
    description:
      "Unified guided camera auto-capture, server-side cutout processing, barcode/QR cert lookup, and offline scan outbox across Web PWA and Mobile.",
  },
  {
    title: "iOS Native SDK Uplift & Geiger Serial Tracking",
    description:
      "On-device Vision OCR, acoustic coin ping FFT, Core NFC slab tags, BLE scale/label support, Face ID lock, and Geiger bar back-serial duplicate protection.",
  },
  {
    title: "Expanded Numismatic Corpus & Valuation Enrichment",
    description:
      "2,292+ reference rows, offline delta sync, Photograde plates, variety/error triage, and faster inverted-index matching.",
  },
];

export function getWhatsNewStorageKey(version = WHATS_NEW_VERSION): string {
  return `stackerstash.whatsnew.${version}`;
}

export function isWhatsNewDismissed(version = WHATS_NEW_VERSION): boolean {
  if (typeof localStorage === "undefined") return true;
  return localStorage.getItem(getWhatsNewStorageKey(version)) === "1";
}

export function dismissWhatsNew(version = WHATS_NEW_VERSION): void {
  if (typeof localStorage !== "undefined") {
    localStorage.setItem(getWhatsNewStorageKey(version), "1");
  }
}
