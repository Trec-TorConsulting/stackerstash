export const WHATS_NEW_VERSION = "2026.12.15";

export interface WhatsNewEntry {
  title: string;
  description: string;
}

export const WHATS_NEW_ENTRIES: WhatsNewEntry[] = [
  {
    title: "Platform Scans Without a Vision Key",
    description:
      "Try AI identification with a monthly platform scan allowance on Free and paid tiers. Bring-your-own-key stays unlimited and is never metered against that allowance.",
  },
  {
    title: "Coins in 2×2 Flips",
    description:
      "Guided capture and clean cutout now frame the circulating coin inside a cardboard 2×2, so a Lincoln cent is identified as the coin—not the flip packaging.",
  },
  {
    title: "Graded Slab Vault Photos",
    description:
      "PCGS/NGC-style slabs keep a tight rectangular holder cutout plus a coin-face crop when dual extract succeeds—no circular portholes of the full plastic holder.",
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
