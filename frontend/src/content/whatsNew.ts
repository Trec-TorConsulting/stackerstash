export const WHATS_NEW_VERSION = "2026.12.18.2";

export interface WhatsNewEntry {
  title: string;
  description: string;
}

export const WHATS_NEW_ENTRIES: WhatsNewEntry[] = [
  {
    title: "Streamlined Scan & Add Flow",
    description:
      "iOS-inspired 2-path capture (Guided Scan + Upload Photos), clean Front/Back photo review cards with one-tap Swap, and progressive-disclosure item details.",
  },
  {
    title: "Tabbed Item Detail & Vault Filter Sheet",
    description:
      "Item Detail now organizes Overview, Photos, Specs & Grading, and Verification into clean tabs with a More Actions menu; Collection Vault features a dedicated Filter & Sort modal.",
  },
  {
    title: "Focused Navigation & Dashboard Skeletons",
    description:
      "Everyday destinations stay front-and-center in Core navigation while specialized tools live neatly under Tools, paired with smoother Portfolio loading states.",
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
