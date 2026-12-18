export const WHATS_NEW_VERSION = "2026.12.18";

export interface WhatsNewEntry {
  title: string;
  description: string;
}

export const WHATS_NEW_ENTRIES: WhatsNewEntry[] = [
  {
    title: "Collection Completeness & Local Pricing Registry",
    description:
      "Track owned vs. missing coins across US Mint and world checklists on Reports, backed by daily-synced local pricing baselines, spec guardrails, and vault recalibration.",
  },
  {
    title: "US Mint 1793–Present Corpus & SEGS Grading",
    description:
      "Expanded static reference packs cover US Mint series from 1793 to present, fractional bullion, and numismatic holders, plus full SEGS slab support and photo weight/identity checks.",
  },
  {
    title: "iPhone PWA Shell & Install Guide",
    description:
      "Surface Install App everywhere with step-by-step iOS/browser instructions, a native-parity mobile More sheet, theme sync, and a compact Vault Tools drawer.",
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
