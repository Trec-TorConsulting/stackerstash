import type { CollectionItem } from '../services/api';

export interface SpecRow {
  label: string;
  value: string;
}
export interface SpecCard {
  key: string;
  title: string;
  rows: SpecRow[];
}

const present = (v: unknown): boolean =>
  v !== null && v !== undefined && String(v).trim() !== '' && String(v) !== 'NONE';

const num = (v: unknown): number | null => {
  if (v === null || v === undefined || v === '') return null;
  const n = Number(v);
  return Number.isFinite(n) ? n : null;
};

export const WEIGHT_UNIT_LABELS: Record<string, string> = {
  OZ_T: 'ozt',
  G: 'g',
  KG: 'kg',
  OZ_AVDP: 'oz',
};

export function formatVaultWeight(item: {
  weight_value?: number | string | null;
  weight_unit?: string | null;
  fine_troy_oz?: number | string | null;
}): string | null {
  const entered = num(item.weight_value);
  if (entered === null || entered <= 0) return null;
  const unit = WEIGHT_UNIT_LABELS[String(item.weight_unit || '')] || item.weight_unit || '';
  const enteredLabel = `${entered} ${unit}`.trim();
  const fine = num(item.fine_troy_oz);
  if (fine !== null && fine > 0) return `${enteredLabel} · ${fine} ozt fine`;
  return enteredLabel;
}

export const fmtMoney = (v: unknown): string | null => {
  const n = num(typeof v === 'string' ? v.replace(/[$,]/g, '') : v);
  if (n === null) return null;
  return `$${n.toLocaleString('en-US', { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
};

function rows(entries: Array<[string, unknown, ((v: unknown) => string)?]>): SpecRow[] {
  return entries
    .filter(([, v]) => present(v))
    .map(([label, v, fmt]) => ({ label, value: fmt ? fmt(v) : String(v) }));
}

/** Category-aware specification cards (coin / paper / bullion / card / grading / provenance). */
export function buildSpecCards(item: CollectionItem): SpecCard[] {
  const cards: SpecCard[] = [];
  const category = (item.category || '').toUpperCase();
  const weightUnit = WEIGHT_UNIT_LABELS[String(item.weight_unit || '')] || item.weight_unit || '';
  const weight =
    num(item.weight_value) && num(item.weight_value)! > 0
      ? `${num(item.weight_value)} ${weightUnit}`.trim()
      : null;

  const identity = rows([
    ['Year', item.year],
    ['Mint Mark', item.mint_mark],
    ['Denomination', item.denomination],
    ['Country', item.country],
    ['Mint / Refiner', item.mint_or_refiner],
    ['Series', item.series],
    ['Variety', item.variety],
    ['VAM #', item.vam_number],
    ['FS #', item.fs_number],
    ['Overton #', item.overton_number],
    ['Sheldon #', item.sheldon_number],
    ['CONECA #', item.coneca_number],
    ['Breen #', item.breen_number],
    ['Snow #', item.snow_number],
    [
      'Attribution Status',
      item.attribution_status && item.attribution_status !== 'UNCHECKED'
        ? item.attribution_status.replace(/_/g, ' ')
        : null,
    ],
    [
      'Error Classification',
      item.error_classification && item.error_classification !== 'NONE'
        ? item.error_classification.replace(/_/g, ' ')
        : null,
    ],
    [
      'PMD Type',
      item.pmd_type && item.pmd_type !== 'NONE' ? item.pmd_type.replace(/_/g, ' ') : null,
    ],
    ['Error Type', item.error_type],
    [
      'Key Date Tier',
      item.key_date_tier && item.key_date_tier !== 'COMMON'
        ? item.key_date_tier.replace(/_/g, ' ')
        : item.is_key_date
          ? 'KEY DATE'
          : null,
    ],
    ['Mintage', item.mintage, (v) => Number(v).toLocaleString('en-US')],
    [
      'Survival (Estimate, Total)',
      item.survival_estimate_total,
      (v) =>
        `${Number(v).toLocaleString('en-US')} (Estimate${
          (item as { estimate_source?: string }).estimate_source
            ? ` · ${(item as { estimate_source?: string }).estimate_source}`
            : ''
        })`,
    ],
    [
      'Survival (Estimate, MS-65)',
      item.survival_estimate_ms65,
      (v) =>
        `${Number(v).toLocaleString('en-US')} (Estimate${
          (item as { estimate_source?: string }).estimate_source
            ? ` · ${(item as { estimate_source?: string }).estimate_source}`
            : ''
        })`,
    ],
    [
      'MS-65 / Mintage Ratio',
      item.survival_estimate_ms65 && item.mintage
        ? `${((Number(item.survival_estimate_ms65) / Number(item.mintage)) * 100).toFixed(4)}%`
        : null,
    ],
    [
      'Cert Population',
      item.cert_population !== undefined && item.cert_population !== null
        ? `${Number(item.cert_population).toLocaleString('en-US')}${
            item.cert_population_higher !== undefined && item.cert_population_higher !== null
              ? ` (${Number(item.cert_population_higher).toLocaleString('en-US')} higher)`
              : ''
          }`
        : null,
    ],
    [
      'Transition Variant',
      item.transition_variant ? item.transition_variant.replace(/_/g, ' ') : null,
    ],
    ['Quantity', item.quantity && Number(item.quantity) > 1 ? item.quantity : null],
  ]);
  if (identity.length) {
    cards.push({
      key: 'identity',
      title: category === 'PAPER' ? 'NOTE DETAILS' : category === 'CARD' ? 'CARD DETAILS' : 'IDENTIFICATION',
      rows: identity,
    });
  }

  if (category === 'CARD' || item.is_card_item) {
    const card = rows([
      ['Game', item.card_game],
      ['Set', item.set_name],
      ['Set Code', item.set_code],
      ['Card #', item.card_number],
      ['Rarity', item.rarity],
      ['Finish', item.card_finish],
      ['Edition', item.card_edition],
      ['Language', item.language],
      ['Raw Condition', item.raw_condition],
    ]);
    if (card.length) cards.push({ key: 'card', title: 'TRADING CARD', rows: card });
  }

  if (category === 'PAPER') {
    const paper = rows([
      ['Serial Number', item.serial_number],
      ['FRB District', item.frb_district],
      ['Series Year', item.series_year],
      ['Friedberg #', item.friedberg_number],
      ['Pick #', item.pick_number],
      ['Star Note', item.is_star_note ? (item.star_note_rarity_tier && item.star_note_rarity_tier !== 'NONE' ? item.star_note_rarity_tier.replace(/_/g, ' ') : 'Yes') : null],
      ['Paper Quality', item.paper_quality_designation && item.paper_quality_designation !== 'NONE' ? item.paper_quality_designation : null],
      ['Goldback State', item.goldback_state],
      ['Seal Color', item.seal_color],
      [
        'Fancy Serial Tags',
        Array.isArray(item.fancy_serial_tags) && item.fancy_serial_tags.length
          ? item.fancy_serial_tags.join(', ')
          : null,
      ],
    ]);
    if (paper.length) cards.push({ key: 'paper', title: 'PAPER CURRENCY', rows: paper });
  }

  const bullionMeta = rows([
    ['Refiner', item.refiner_id],
    [
      'Accreditation',
      item.refiner_accreditation && item.refiner_accreditation !== 'NONE'
        ? item.refiner_accreditation.replace(/_/g, ' ')
        : null,
    ],
    ['Assay Serial', item.assay_serial],
    ['Sealed Assay', item.is_sealed_assay ? 'Yes' : null],
    ['Dimensions', item.bar_dimensions_mm],
  ]);
  if (bullionMeta.length) cards.push({ key: 'bullion_assay', title: 'BULLION & ASSAY', rows: bullionMeta });

  const metal = rows([
    ['Metal', item.metal_type],
    ['Composition', item.composition],
    ['Weight', weight],
    ['Purity', item.purity, (v) => (num(v) && num(v)! > 0 ? `${(num(v)! * 100).toFixed(2)}%` : '')],
    ['Fine Troy Oz', item.fine_troy_oz, (v) => (num(v) && num(v)! > 0 ? `${num(v)} ozt` : '')],
  ]).filter((r) => r.value);
  if (metal.length) cards.push({ key: 'metal', title: 'METAL CONTENT', rows: metal });

  const physical = rows([
    ['Diameter', item.diameter_mm, (v) => `${v} mm`],
    ['Thickness', item.thickness_mm, (v) => `${v} mm`],
    ['Gross Weight', item.gross_weight_grams, (v) => `${v} g`],
    ['Edge', item.edge_type],
    ['Designer', item.designer],
  ]);
  if (physical.length) cards.push({ key: 'physical', title: 'PHYSICAL SPECS', rows: physical });

  const grading = rows([
    ['Grading Service', item.grading_service],
    ['Grade', item.grade],
    ['Cert Number', item.cert_number],
    ['Estimated Grade', item.grade ? null : item.estimated_grade],
    ['Estimated Range', item.estimated_grade_range],
  ]);
  if (grading.length) cards.push({ key: 'grading', title: 'GRADING', rows: grading });

  const purchase = rows([
    ['Purchase Price', item.purchase_price, (v) => fmtMoney(v) || String(v)],
    ['Purchase Date', item.purchase_date],
    ['Vendor', item.vendor],
    ['Container', item.container_name],
    ['Status', item.status, (v) => String(v).replace(/_/g, ' ')],
  ]);
  if (purchase.length) cards.push({ key: 'provenance', title: 'PURCHASE & STORAGE', rows: purchase });

  const attrs = ((item as unknown as Record<string, unknown>).attributes || {}) as Record<string, unknown>;
  const nestedSpecs = (attrs.specs || {}) as Record<string, unknown>;
  const fit = (attrs.storage_fit || nestedSpecs.storage_fit) as Record<string, any> | undefined;
  const pvcRisk = Boolean(fit?.pvc_risk || attrs.pvc_risk);
  const storageRows = rows([
    [
      'Preservation Alert',
      pvcRisk
        ? fit?.flip_fit?.preservation_alert ||
          'PVC Flip Detected: Re-house into archival Mylar (Saflip) or Air-Tite capsule.'
        : null,
    ],
    ['Air-Tite Capsule', fit?.air_tite_capsule?.model],
    ['Tube OD Family', fit?.tube_od_family?.tube_model],
    ['Lighthouse CAPS', fit?.multi_brand_capsules?.lighthouse_caps?.series],
    ['2x2 Flip Window', fit?.flip_fit?.window_fit?.label],
    ['Bar Capsule', fit?.bar_capsule_fit?.capsule],
    ['Bar Holder', fit?.bar_holder?.label],
  ]);
  if (storageRows.length) cards.push({ key: 'storage_fit', title: 'STORAGE & PRESERVATION', rows: storageRows });

  return cards;
}
