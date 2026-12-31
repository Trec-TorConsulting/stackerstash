/** Best-of-both merge for Front + Back identify candidates (mirrors backend identify_merge). */
import { canonicalizeClientCandidate } from "./canonicalIdentity";

export type FieldConflict = {
  field: string;
  front_value: unknown;
  back_value: unknown;
  front_confidence: number;
  back_confidence: number;
};

export type MergeResult = {
  merged: Record<string, unknown>;
  conflicts: FieldConflict[];
  field_confidences: Record<string, number>;
};

const LABEL_FIELDS = new Set([
  "cert_number",
  "grading_service",
  "grade",
  "slab_designation",
  "serial_number",
  "set_name",
  "set_code",
  "card_number",
  "barcode",
]);

const MERGE_FIELDS = [
  "title",
  "category",
  "country",
  "year",
  "mint_or_refiner",
  "denomination",
  "series",
  "metal_type",
  "grading_service",
  "cert_number",
  "grade",
  "slab_designation",
  "estimated_grade",
  "serial_number",
  "card_game",
  "set_name",
  "set_code",
  "card_number",
  "rarity",
  "card_finish",
  "card_edition",
  "language",
  "raw_condition",
  "notes",
  "taxonomy_path",
] as const;

function conf(face: Record<string, unknown>, key: string, fallback = 0): number {
  const fc = face.field_confidences;
  if (fc && typeof fc === "object" && key in (fc as Record<string, unknown>)) {
    const v = Number((fc as Record<string, unknown>)[key]);
    return Number.isFinite(v) ? v : fallback;
  }
  const ai = Number(face.ai_confidence ?? fallback);
  return Number.isFinite(ai) ? ai : fallback;
}

function labelStrength(face: Record<string, unknown>): number {
  let score = 0;
  if (String(face.cert_number || "").trim()) score += 1;
  if (String(face.grading_service || "").trim() && face.grading_service !== "NONE") score += 0.5;
  if (String(face.grade || "").trim()) score += 0.35;
  if (String(face.serial_number || "").trim()) score += 0.25;
  if (String(face.set_name || face.card_number || "").trim()) score += 0.25;
  return score;
}

function isEmpty(v: unknown): boolean {
  return v == null || v === "" || (Array.isArray(v) && v.length === 0);
}

export function mergeIdentifyFaces(
  front: Record<string, unknown> | null | undefined,
  back: Record<string, unknown> | null | undefined,
  nearTieDelta = 0.08,
): MergeResult {
  const f = { ...(front || {}) };
  const b = { ...(back || {}) };
  if (!front && !back) return { merged: {}, conflicts: [], field_confidences: {} };
  if (front && !back) {
    return {
      merged: f,
      conflicts: [],
      field_confidences: { ...((f.field_confidences as Record<string, number>) || {}) },
    };
  }
  if (back && !front) {
    return {
      merged: b,
      conflicts: [],
      field_confidences: { ...((b.field_confidences as Record<string, number>) || {}) },
    };
  }

  const frontLabel = labelStrength(f);
  const backLabel = labelStrength(b);
  const merged: Record<string, unknown> = {};
  const confidences: Record<string, number> = {};
  const conflicts: FieldConflict[] = [];

  for (const key of MERGE_FIELDS) {
    const fv = f[key];
    const bv = b[key];
    const fc = conf(f, key);
    const bc = conf(b, key);
    if (isEmpty(fv) && isEmpty(bv)) continue;
    if (isEmpty(fv)) {
      merged[key] = bv;
      confidences[key] = bc;
      continue;
    }
    if (isEmpty(bv)) {
      merged[key] = fv;
      confidences[key] = fc;
      continue;
    }
    if (fv === bv) {
      merged[key] = fv;
      confidences[key] = Math.max(fc, bc);
      continue;
    }
    if (LABEL_FIELDS.has(key)) {
      if (frontLabel > backLabel + 0.05) {
        merged[key] = fv;
        confidences[key] = fc;
        continue;
      }
      if (backLabel > frontLabel + 0.05) {
        merged[key] = bv;
        confidences[key] = bc;
        continue;
      }
    }
    if (Math.abs(fc - bc) <= nearTieDelta) {
      conflicts.push({
        field: key,
        front_value: fv,
        back_value: bv,
        front_confidence: fc,
        back_confidence: bc,
      });
      if (bc > fc) {
        merged[key] = bv;
        confidences[key] = bc;
      } else {
        merged[key] = fv;
        confidences[key] = fc;
      }
      continue;
    }
    if (bc > fc) {
      merged[key] = bv;
      confidences[key] = bc;
    } else {
      merged[key] = fv;
      confidences[key] = fc;
    }
  }

  merged.ai_confidence = Math.max(Number(f.ai_confidence || 0), Number(b.ai_confidence || 0));
  merged.field_confidences = confidences;
  return {
    merged: canonicalizeClientCandidate(merged),
    conflicts,
    field_confidences: confidences,
  };
}
