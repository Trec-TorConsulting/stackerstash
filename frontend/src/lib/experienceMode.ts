export type ExperienceMode = "BEGINNER" | "ADVANCED" | "DEALER";

export const EXPERIENCE_MODE_META: Record<
  ExperienceMode,
  { label: string; shortLabel: string; description: string }
> = {
  BEGINNER: {
    label: "Beginner (Guided Discovery)",
    shortLabel: "Beginner",
    description: "Plain-English melt takeaways, scale prompts, and Top-10 PMD false-alarm checks.",
  },
  ADVANCED: {
    label: "Advanced (Attribution)",
    shortLabel: "Advanced",
    description: "Inline FS/VAM/Overton/Sheldon pickers, strike chips, and survival vs. mintage specs.",
  },
  DEALER: {
    label: "Dealer View (Speed & Attribution)",
    shortLabel: "Dealer",
    description: "High-density layout preference with all attribution & verification tools expanded.",
  },
};

export interface BeginnerCallout {
  kind: "metal" | "key_date" | "transition" | "pmd";
  title: string;
  body: string;
}

export const TOP_10_PMD_FALSE_ALARMS: ReadonlyArray<{ title: string; cue: string }> = [
  { title: "Machine / Strike Doubling", cue: "Flat, shelf-like step with reduced letter width — worthless vs. true doubled die." },
  { title: "Dryer Coin", cue: "Smooth, rolled-up thick rim from tumbling in a drum dryer — not a broadstrike." },
  { title: "Vise Job / Squeeze", cue: "Mirror-image reversed letters pressed into the surface from another coin." },
  { title: "Zinc Plating Blisters", cue: "Tiny bubbles on 1982+ copper-plated zinc cents caused by trapped gas." },
  { title: "Die Deterioration Doubling", cue: "Mushy radial shadow stretching toward the rim on worn dies." },
  { title: "Post-Mint Plated / Colored", cue: "Gold/silver/platinum-plated normal coins sold as novelties — worth face value." },
  { title: "Acid / Environmental Corrosion", cue: "Pitted, dark, or eaten surfaces from soil, bleach, or cup-holder liquids." },
  { title: "Spooned / Hammered Edge", cue: "Beaten flat rim from tapping with a spoon to make a ring blank." },
  { title: "Altered Date or Mintmark", cue: "Added S/D mintmark or shaved digit (common on 1909-S VDB & 1916-D fakes)." },
  { title: "Rim Dings & Parking-Lot Wear", cue: "Crushed edges, scratches, and road rash occurring after leaving the Mint." },
];

export function normalizeExperienceMode(raw?: string | null): ExperienceMode {
  const up = (raw || "").toUpperCase();
  if (up === "ADVANCED" || up === "DEALER") return up;
  return "BEGINNER";
}

export function formatBeginnerCallouts(item: {
  title?: string | null;
  series?: string | null;
  year?: string | number | null;
  denomination?: string | null;
  metal_type?: string | null;
  purity?: string | number | null;
  mintage?: number | null;
  is_key_date?: boolean;
  key_date_tier?: string | null;
  transition_variant?: string | null;
}): BeginnerCallout[] {
  const out: BeginnerCallout[] = [];
  const metal = (item.metal_type || "").toUpperCase();
  const purity = Number(item.purity || 0);
  const yearStr = String(item.year || "");
  const year = parseInt(yearStr.replace(/\D/g, ""), 10);
  const haystack = `${item.title || ""} ${item.series || ""} ${item.denomination || ""}`.toLowerCase();

  // Plain-English metallurgy
  if (metal === "SILVER") {
    const pct = purity > 0 && purity <= 1 ? Math.round(purity * 1000) / 10 : null;
    out.push({
      kind: "metal",
      title: pct ? `${pct}% Silver — worth at least melt value` : "Silver — worth at least melt value",
      body: "Precious metal content gives this item an intrinsic bullion floor even if heavily worn.",
    });
  } else if (metal === "GOLD") {
    out.push({
      kind: "metal",
      title: "Gold — high intrinsic melt value",
      body: "Verify exact weight, diameter, and magnetic slide before buying or selling.",
    });
  }

  // Key date / low mintage
  if (
    item.is_key_date ||
    item.key_date_tier === "KEY_DATE" ||
    item.key_date_tier === "CONDITIONAL_RARITY" ||
    (item.mintage && item.mintage > 0 && item.mintage < 1_000_000)
  ) {
    out.push({
      kind: "key_date",
      title: "Low-mintage key date — verify carefully",
      body: item.mintage
        ? `Only ${item.mintage.toLocaleString()} originally struck. Check mintmark placement and weight before attributing.`
        : "Flagged as a scarce key date or conditional rarity. Authenticate carefully.",
    });
  }

  // Transition-year scale/visual prompts
  if (year === 1982 && /\b(?:cent|penny|1c)\b/.test(haystack)) {
    out.push({
      kind: "transition",
      title: "1982 Cent Scale Check Required",
      body: "Put this coin on a pocket scale: ~3.11 g = Copper, ~2.50 g = Zinc. Also compare Large vs. Small Date.",
    });
  } else if (year === 1943 && /\b(?:cent|penny|1c)\b/.test(haystack)) {
    out.push({
      kind: "transition",
      title: "1943 Wartime Steel Cent Check",
      body: "Normal 1943 cents weigh 2.70 g and stick to a magnet. A non-magnetic 3.11 g bronze cent requires certification.",
    });
  } else if (year >= 1942 && year <= 1945 && /\b(?:nickel|5c)\b/.test(haystack)) {
    out.push({
      kind: "transition",
      title: "1942–1945 War Nickel Check",
      body: "Look for a large P, D, or S ABOVE the Monticello dome (35% silver). No mintmark or right-side mark = 0% silver.",
    });
  } else if (year >= 1965 && year <= 1970 && /\b(?:half|50c)\b/.test(haystack)) {
    out.push({
      kind: "transition",
      title: "1965–1970 40% Silver Kennedy Half",
      body: "These transitional halves contain 40% silver (11.50 g, pale edge band) — worth well above face value.",
    });
  } else if (year === 1979 && /\b(?:anthony|sba|dollar)\b/.test(haystack)) {
    out.push({
      kind: "transition",
      title: "1979-P SBA Wide vs. Narrow Rim",
      body: "Compare the gap between '1979' and the bottom rim: nearly touching = scarcer Wide Rim (Near Date).",
    });
  }

  return out;
}
