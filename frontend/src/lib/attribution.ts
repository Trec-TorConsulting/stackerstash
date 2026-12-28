import overlayData from "../data/dieMarkerOverlays.json";

export type AttributionStatus = "UNCHECKED" | "CONFIRMED" | "PMD_RULED_OUT" | "NEEDS_REVIEW";
export type ErrorClassification =
  | "NONE"
  | "DIE_VARIETY"
  | "PLANCHET_ERROR"
  | "STRIKING_ERROR"
  | "DIE_ERROR"
  | "PMD";
export type PmdType =
  | "NONE"
  | "MACHINE_DOUBLING"
  | "DRYER_COIN"
  | "VISE_JOB"
  | "PLATING_BLISTER"
  | "DIE_DETERIORATION"
  | "ACID_CORROSION"
  | "SPOONED_EDGE"
  | "POST_MINT_PLATED"
  | "ALTERED_DATE_MINTMARK"
  | "OTHER_PMD";

export const ATTRIBUTION_STATUS_LABELS: Record<string, string> = {
  UNCHECKED: "Unchecked",
  CONFIRMED: "Confirmed Variety / Error",
  PMD_RULED_OUT: "Ruled Out (PMD)",
  NEEDS_REVIEW: "Needs Review",
};

export const ERROR_CLASSIFICATION_LABELS: Record<string, string> = {
  NONE: "None",
  DIE_VARIETY: "Die Variety",
  PLANCHET_ERROR: "Planchet Error",
  STRIKING_ERROR: "Striking Error",
  DIE_ERROR: "Die Error",
  PMD: "Post-Mint Damage",
};

export const PMD_TYPE_LABELS: Record<string, string> = {
  NONE: "None",
  MACHINE_DOUBLING: "Machine / Strike Doubling",
  DRYER_COIN: "Dryer Coin",
  VISE_JOB: "Vise Job / Squeeze",
  PLATING_BLISTER: "Zinc Plating Blister",
  DIE_DETERIORATION: "Die Deterioration Doubling",
  ACID_CORROSION: "Acid / Environmental Corrosion",
  SPOONED_EDGE: "Spooned / Hammered Edge",
  POST_MINT_PLATED: "Post-Mint Plated",
  ALTERED_DATE_MINTMARK: "Altered Date / Mintmark",
  OTHER_PMD: "Other PMD",
};

export interface DieMarkerZone {
  side: "OBVERSE" | "REVERSE";
  shape: "circle" | "arc" | "rect" | "polygon";
  cx?: number;
  cy?: number;
  r?: number;
  start_deg?: number;
  end_deg?: number;
  x?: number;
  y?: number;
  w?: number;
  h?: number;
  points?: string;
  clock_face: string;
  label: string;
  cue: string;
}

export interface DieMarkerOverlayDef {
  id: string;
  series: string;
  year?: number;
  mint_mark?: string;
  catalog_code?: string;
  title: string;
  zones: DieMarkerZone[];
}

export interface TriageOutcome {
  error_classification: ErrorClassification;
  pmd_type: PmdType;
  attribution_status: AttributionStatus;
  title: string;
  beginner_summary: string;
  next_action: string;
}

export interface AttributionPatch {
  attribution_status: AttributionStatus;
  error_classification: ErrorClassification;
  pmd_type: PmdType;
  fs_number?: string;
  vam_number?: string;
  overton_number?: string;
  sheldon_number?: string;
  coneca_number?: string;
}

export function normalizeAttributionCode(catalog: string, raw: string | null | undefined): string {
  if (!raw) return "";
  const cleaned = raw
    .replace(/[\u2010-\u2015\u2212]/g, "-")
    .trim()
    .replace(/^#+/, "")
    .trim()
    .replace(/\s+/g, " ")
    .toUpperCase();
  if (!cleaned) return "";
  const kind = catalog.replace(/_number$/i, "").toUpperCase();
  if (kind === "FS") {
    return cleaned.startsWith("FS")
      ? `FS-${cleaned.slice(2).replace(/^[-\s]+/, "").replace(/\s+/g, "-")}`
      : `FS-${cleaned.replace(/\s+/g, "-")}`;
  }
  if (kind === "VAM") {
    return cleaned.startsWith("VAM")
      ? `VAM-${cleaned.slice(3).replace(/^[-\s]+/, "").replace(/\s+/g, "-")}`
      : `VAM-${cleaned.replace(/\s+/g, "-")}`;
  }
  if (kind === "OVERTON" || kind === "O") {
    if (cleaned.startsWith("OVERTON")) return `O-${cleaned.slice(7).replace(/^[-\s]+/, "")}`;
    if (cleaned.startsWith("O-") || cleaned.startsWith("O ")) return `O-${cleaned.slice(1).replace(/^[-\s]+/, "")}`;
    return /^O\d/.test(cleaned) ? `O-${cleaned.slice(1)}` : `O-${cleaned.replace(/\s+/g, "-")}`;
  }
  if (kind === "SHELDON" || kind === "S") {
    if (cleaned.startsWith("SHELDON")) return `S-${cleaned.slice(7).replace(/^[-\s]+/, "")}`;
    if (cleaned.startsWith("NC")) return `NC-${cleaned.slice(2).replace(/^[-\s]+/, "")}`;
    if (cleaned.startsWith("S-") || cleaned.startsWith("S ")) return `S-${cleaned.slice(1).replace(/^[-\s]+/, "")}`;
    return /^S\d/.test(cleaned) ? `S-${cleaned.slice(1)}` : `S-${cleaned.replace(/\s+/g, "-")}`;
  }
  if (kind === "CONECA") {
    const m = /^(DDO|DDR|RPM|OMM|DMO|BIE|RPD)[-\s]?(\d{1,3})([A-Z]?)$/.exec(cleaned);
    if (m) return `${m[1]}-${m[2].padStart(3, "0")}${m[3]}`;
    return cleaned.replace(/\s+/g, "-");
  }
  if (kind === "BREEN" || kind === "B") {
    if (cleaned.startsWith("BREEN")) return `B-${cleaned.slice(5).replace(/^[-\s]+/, "")}`;
    if (cleaned.startsWith("B-") || cleaned.startsWith("B ")) return `B-${cleaned.slice(1).replace(/^[-\s]+/, "")}`;
    return /^B\d/.test(cleaned) ? `B-${cleaned.slice(1)}` : `B-${cleaned.replace(/\s+/g, "-")}`;
  }
  if (kind === "SNOW") {
    const base = cleaned.startsWith("SNOW") ? cleaned.slice(4).replace(/^[-\s]+/, "") : cleaned;
    const ms = /^S(\d+)[-\s](\d+[A-Z]?)$/.exec(base);
    if (ms) return `S${ms[1]}-${ms[2]}`;
    if (base.startsWith("S-") || base.startsWith("S ")) return `S-${base.slice(1).replace(/^[-\s]+/, "")}`;
    return /^\d/.test(base) ? `S-${base}` : base.replace(/\s+/g, "-");
  }
  return cleaned.replace(/\s+/g, "-");
}

export function routeCatalogCodeToField(
  rawCode: string | null | undefined,
  seriesHint = ""
): Partial<Record<"fs_number" | "vam_number" | "overton_number" | "sheldon_number" | "coneca_number", string>> {
  const code = (rawCode || "").trim().toUpperCase();
  if (!code) return {};
  if (code.startsWith("FS-") || code.startsWith("FS ")) return { fs_number: normalizeAttributionCode("fs", code) };
  if (code.startsWith("VAM-") || code.startsWith("VAM ")) return { vam_number: normalizeAttributionCode("vam", code) };
  if (code.startsWith("O-") || code.startsWith("OVERTON")) return { overton_number: normalizeAttributionCode("overton", code) };
  if (code.startsWith("NC-") || code.startsWith("SHELDON")) return { sheldon_number: normalizeAttributionCode("sheldon", code) };
  if (code.startsWith("S-") && /CENT|LARGE/i.test(seriesHint)) return { sheldon_number: normalizeAttributionCode("sheldon", code) };
  if (/^(DDO|DDR|RPM|OMM|DMO|BIE|RPD)[-\s]?\d/.test(code)) return { coneca_number: normalizeAttributionCode("coneca", code) };
  return {};
}

export function findDieMarkerOverlay(opts: {
  series?: string;
  title?: string;
  year?: string | number | null;
  mintMark?: string;
  catalogCode?: string;
}): DieMarkerOverlayDef {
  const overlays = (overlayData.overlays || []) as DieMarkerOverlayDef[];
  const yearNum = opts.year ? parseInt(String(opts.year), 10) : NaN;
  const mm = (opts.mintMark || "").trim().toUpperCase();
  const seriesBlob = `${opts.series || ""} ${opts.title || ""}`.toLowerCase();
  const code = (opts.catalogCode || "").trim().toUpperCase();

  const exact = overlays.find((o) => {
    if (o.series === "*") return false;
    const sMatch = seriesBlob.includes(o.series.toLowerCase()) ||
      (o.series.toLowerCase().includes("wisconsin") && seriesBlob.includes("wisconsin")) ||
      (o.series.toLowerCase().includes("lincoln") && seriesBlob.includes("lincoln")) ||
      (o.series.toLowerCase().includes("buffalo") && seriesBlob.includes("buffalo") && seriesBlob.includes("nickel")) ||
      (o.series.toLowerCase().includes("capped bust") && seriesBlob.includes("bust")) ||
      (o.series.toLowerCase().includes("large cent") && seriesBlob.includes("large cent"));
    if (!sMatch) return false;
    if (o.year && !Number.isNaN(yearNum) && o.year !== yearNum) return false;
    if (o.mint_mark && mm && o.mint_mark !== mm) return false;
    if (o.catalog_code && code && o.catalog_code === code) return true;
    return Boolean(o.year && !Number.isNaN(yearNum) && o.year === yearNum);
  });

  if (exact) return exact;

  const bySeries = overlays.find((o) => {
    if (o.series === "*" || o.year) return false;
    return seriesBlob.includes(o.series.toLowerCase()) ||
      (o.series.toLowerCase().includes("capped bust") && seriesBlob.includes("bust")) ||
      (o.series.toLowerCase().includes("large cent") && seriesBlob.includes("large cent"));
  });

  if (bySeries) return bySeries;

  return overlays[overlays.length - 1];
}

const PROOF_OR_MINT_SET_RE = /\b(?:proof|mint|prestige|premier)\s+set\b/i;

export function findSpecificDieMarkerOverlay(opts: {
  series?: string | null;
  title?: string | null;
  year?: string | number | null;
  mintMark?: string | null;
  catalogCode?: string | null;
}): DieMarkerOverlayDef | null {
  const overlays = (overlayData.overlays || []) as DieMarkerOverlayDef[];
  const yearNum = opts.year ? parseInt(String(opts.year), 10) : NaN;
  const mm = (opts.mintMark || "").trim().toUpperCase();
  const seriesBlob = `${opts.series || ""} ${opts.title || ""}`.toLowerCase();
  const code = (opts.catalogCode || "").trim().toUpperCase();

  if (PROOF_OR_MINT_SET_RE.test(seriesBlob) && !code) {
    return null;
  }

  const exact = overlays.find((o) => {
    if (o.series === "*") return false;
    const sMatch =
      seriesBlob.includes(o.series.toLowerCase()) ||
      (o.series.toLowerCase().includes("wisconsin") && seriesBlob.includes("wisconsin")) ||
      (o.series.toLowerCase().includes("lincoln") && seriesBlob.includes("lincoln")) ||
      (o.series.toLowerCase().includes("buffalo") &&
        seriesBlob.includes("buffalo") &&
        seriesBlob.includes("nickel")) ||
      (o.series.toLowerCase().includes("capped bust") && seriesBlob.includes("bust")) ||
      (o.series.toLowerCase().includes("large cent") && seriesBlob.includes("large cent"));
    if (!sMatch) return false;
    if (o.year && !Number.isNaN(yearNum) && o.year !== yearNum) return false;
    if (o.mint_mark && mm && o.mint_mark !== mm) return false;
    if (o.catalog_code && code && o.catalog_code === code) return true;
    return Boolean(o.year && !Number.isNaN(yearNum) && o.year === yearNum);
  });

  if (exact) return exact;

  const bySeries = overlays.find((o) => {
    if (o.series === "*" || o.year) return false;
    if (o.id === "lincoln_close_wide_am" && !Number.isNaN(yearNum) && (yearNum < 1992 || yearNum > 2000)) {
      return false;
    }
    return (
      seriesBlob.includes(o.series.toLowerCase()) ||
      (o.series.toLowerCase().includes("capped bust") && seriesBlob.includes("bust")) ||
      (o.series.toLowerCase().includes("large cent") && seriesBlob.includes("large cent"))
    );
  });

  return bySeries || null;
}

export function isEligibleForCoinTriage(item: {
  category?: string | null;
  title?: string | null;
  series?: string | null;
  grading_service?: string | null;
  card_game?: string | null;
  error_type?: string | null;
  variety?: string | null;
  fs_number?: string | null;
  vam_number?: string | null;
  overton_number?: string | null;
  sheldon_number?: string | null;
  coneca_number?: string | null;
  error_classification?: string | null;
}): boolean {
  const cat = String(item.category || "COIN").toUpperCase();
  if (!["COIN", "SLAB", "FLIPPER", "ROUND"].includes(cat)) return false;
  if (cat === "SLAB" && item.card_game) return false;
  const hasExplicitAttribution = Boolean(
    (item.error_type || "").trim() ||
      (item.variety || "").trim() ||
      (item.fs_number || "").trim() ||
      (item.vam_number || "").trim() ||
      (item.overton_number || "").trim() ||
      (item.sheldon_number || "").trim() ||
      (item.coneca_number || "").trim() ||
      (item.error_classification && item.error_classification !== "NONE")
  );
  if (PROOF_OR_MINT_SET_RE.test(`${item.series || ""} ${item.title || ""}`) && !hasExplicitAttribution) {
    return false;
  }
  return true;
}
