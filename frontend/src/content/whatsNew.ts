export const WHATS_NEW_VERSION = "2026.12.10";

export interface WhatsNewEntry {
  title: string;
  description: string;
}

export const WHATS_NEW_ENTRIES: WhatsNewEntry[] = [
  {
    title: "Command Palette (Cmd/Ctrl+K)",
    description:
      "Jump directly to any vault destination or search items in your active vault from anywhere in the app.",
  },
  {
    title: "Light, Dark & System Appearance",
    description:
      "Switch between Light, Dark, or OS System theme in Settings with instant pre-paint persistence.",
  },
  {
    title: "One-Tap Stacker Presets & Sample Vault",
    description:
      "Quick-add 1 oz Silver Maple, 10 oz Silver Bar, $10 Face 90% Constitutional Silver, 1/10 oz Gold Eagle, and 1 Goldback — or explore an empty vault with one-click sample items.",
  },
  {
    title: "Hardened Sessions & Active Devices",
    description:
      "Web sessions now use short-lived in-memory access tokens paired with an HTTP-only refresh cookie, plus full device management in Settings.",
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
