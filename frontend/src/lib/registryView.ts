import type { CustomSlotInput, RegistrySlotItem } from "./api";

export const GRADING_SERVICES = [
  "NONE",
  "PCGS",
  "NGC",
  "CACG",
  "ANACS",
  "PMG",
  "PSA",
  "BGS",
  "CGC",
  "SGC",
  "TAG",
  "ICG",
  "SEGS",
  "OTHER",
] as const;

export const CUSTOM_SLOT_HELP =
  "One slot per line: label, year, mint mark, denomination key, keywords (; separated), weight";

export function parseCustomSlots(text: string): { slots: CustomSlotInput[]; errors: string[] } {
  const slots: CustomSlotInput[] = [];
  const errors: string[] = [];
  text.split(/\r?\n/).forEach((raw, idx) => {
    const line = raw.trim();
    if (!line || line.toLowerCase().startsWith("label,")) return;
    const [label, year, mint, denom, keywords, weight] = line.split(",").map((c) => c.trim());
    if (!label) {
      errors.push(`Line ${idx + 1}: label is required.`);
      return;
    }
    const criteria: Record<string, unknown> = {};
    if (year) {
      const y = Number(year);
      if (!Number.isInteger(y) || y < 1 || y > 3000) {
        errors.push(`Line ${idx + 1}: invalid year "${year}".`);
        return;
      }
      criteria.year = y;
    }
    if (mint) criteria.mint_mark = mint.toUpperCase();
    if (denom) criteria.denomination = denom.toLowerCase();
    if (keywords) {
      criteria.keywords_any = keywords
        .split(";")
        .map((k) => k.trim().toLowerCase())
        .filter(Boolean);
    }
    let w = 1;
    if (weight) {
      w = Number(weight);
      if (!Number.isFinite(w) || w <= 0 || w > 10) {
        errors.push(`Line ${idx + 1}: weight must be between 0 and 10.`);
        return;
      }
    }
    slots.push({ label, match_criteria: criteria, weight: w });
  });
  return { slots, errors };
}

export function gradeBadgeText(item: Pick<RegistrySlotItem, "grading_service" | "grade" | "is_raw">): string {
  if (item.is_raw) return item.grade ? `Raw ${item.grade}` : "Raw";
  return `${item.grading_service} ${item.grade}`.trim();
}

export function formatSigned(value: number, digits = 2): string {
  const fixed = value.toFixed(digits);
  return value > 0 ? `+${fixed}` : fixed;
}

export function downloadTextFile(filename: string, content: string, contentType: string): void {
  const blob = new Blob([content], { type: contentType });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}
