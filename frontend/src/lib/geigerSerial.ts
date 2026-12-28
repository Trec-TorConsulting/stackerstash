export interface GeigerBarCheckInput {
  title?: string | null;
  mint_or_refiner?: string | null;
  series?: string | null;
  taxonomy_path?: string | null;
  metal_type?: string | null;
  category?: string | null;
}

export const GEIGER_SERIAL_REQUIRED_MESSAGE =
  "Geiger Silver Bars have a serial number stamped on the back — please record it before saving to prevent duplicate scans.";

const NON_SILVER_METALS = ["gold", "copper", "platinum", "palladium"];

export function normalizeSerialForCompare(raw?: string | null): string {
  return String(raw || "")
    .trim()
    .replace(/[\s-]+/g, "")
    .toUpperCase();
}

export function isGeigerSilverBar(input: GeigerBarCheckInput): boolean {
  const cat = String(input.category || "")
    .trim()
    .toUpperCase();
  if (cat === "PAPER" || cat === "CARD") return false;

  const blob = [input.title, input.mint_or_refiner, input.series, input.taxonomy_path]
    .map((v) => String(v || ""))
    .join(" ")
    .toLowerCase();

  if (!blob.includes("geiger")) return false;

  const metal = String(input.metal_type || "")
    .trim()
    .toUpperCase();
  if (metal === "SILVER") return true;
  if (metal === "" || metal === "NONE") {
    const hasSilver = blob.includes("silver") || blob.includes("feinsilber");
    const hasOther = NON_SILVER_METALS.some((m) => blob.includes(m));
    return hasSilver && !hasOther;
  }
  return false;
}
