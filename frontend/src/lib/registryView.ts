import type { CustomSlotInput, RegistrySlotItem, RegistryTemplate } from "./api";

export const TEMPLATE_SUBCATEGORY_ORDER = [
  "US_TYPE",
  "US_CENTS",
  "US_NICKELS",
  "US_DIMES",
  "US_QUARTERS",
  "US_HALVES",
  "US_DOLLARS",
  "BULLION",
  "CURRENCY",
  "WORLD",
  "CARDS",
] as const;

export const TEMPLATE_SUBCATEGORY_LABELS: Record<string, string> = {
  US_TYPE: "U.S. Type Sets",
  US_CENTS: "U.S. Cents",
  US_NICKELS: "U.S. Nickels",
  US_DIMES: "U.S. Dimes",
  US_QUARTERS: "U.S. Quarters",
  US_HALVES: "U.S. Half Dollars",
  US_DOLLARS: "U.S. Dollars",
  BULLION: "Bullion",
  CURRENCY: "Currency & Goldbacks",
  WORLD: "World Coins",
  CARDS: "Trading Cards",
};

export function templateSubcategoryKey(t: Pick<RegistryTemplate, "subcategory" | "category">): string {
  if (t.subcategory && TEMPLATE_SUBCATEGORY_LABELS[t.subcategory]) {
    return t.subcategory;
  }
  if (t.category === "PAPER") return "CURRENCY";
  if (t.category === "CARD") return "CARDS";
  return "US_TYPE";
}

export const TEMPLATE_SECTION_ORDER = [
  "US_COINS",
  "BULLION",
  "US_PAPER",
  "WORLD",
  "CARDS",
] as const;

export const TEMPLATE_SECTION_LABELS: Record<string, string> = {
  US_COINS: "U.S. Coins",
  BULLION: "Sovereign Bullion",
  US_PAPER: "U.S. Paper & Goldbacks",
  WORLD: "World Coins",
  CARDS: "Trading Cards",
};

const SUBCATEGORY_TO_SECTION: Record<string, string> = {
  US_TYPE: "US_COINS",
  US_CENTS: "US_COINS",
  US_NICKELS: "US_COINS",
  US_DIMES: "US_COINS",
  US_QUARTERS: "US_COINS",
  US_HALVES: "US_COINS",
  US_DOLLARS: "US_COINS",
  BULLION: "BULLION",
  CURRENCY: "US_PAPER",
  WORLD: "WORLD",
  CARDS: "CARDS",
};

export function templateSectionKey(t: Pick<RegistryTemplate, "subcategory" | "category">): string {
  return SUBCATEGORY_TO_SECTION[templateSubcategoryKey(t)] ?? "US_COINS";
}

export function groupTemplatesBySubcategory(
  templates: RegistryTemplate[],
): Array<{ key: string; label: string; templates: RegistryTemplate[] }> {
  const buckets = new Map<string, RegistryTemplate[]>();
  for (const t of templates) {
    const key = templateSubcategoryKey(t);
    const list = buckets.get(key) ?? [];
    list.push(t);
    buckets.set(key, list);
  }
  const ordered: Array<{ key: string; label: string; templates: RegistryTemplate[] }> = [];
  for (const key of TEMPLATE_SUBCATEGORY_ORDER) {
    const list = buckets.get(key);
    if (list && list.length > 0) {
      list.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
      ordered.push({ key, label: TEMPLATE_SUBCATEGORY_LABELS[key], templates: list });
    }
  }
  return ordered;
}

export function groupTemplatesBySection(
  templates: RegistryTemplate[],
): Array<{ key: string; label: string; templates: RegistryTemplate[] }> {
  const buckets = new Map<string, RegistryTemplate[]>();
  for (const group of groupTemplatesBySubcategory(templates)) {
    for (const t of group.templates) {
      const key = templateSectionKey(t);
      const list = buckets.get(key) ?? [];
      list.push(t);
      buckets.set(key, list);
    }
  }
  const ordered: Array<{ key: string; label: string; templates: RegistryTemplate[] }> = [];
  for (const key of TEMPLATE_SECTION_ORDER) {
    const list = buckets.get(key);
    if (list && list.length > 0) {
      list.sort((a, b) => a.name.localeCompare(b.name, undefined, { sensitivity: "base" }));
      ordered.push({ key, label: TEMPLATE_SECTION_LABELS[key], templates: list });
    }
  }
  return ordered;
}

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
