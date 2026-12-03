/**
 * POS sales-tax engine (mirror of `backend/apps/pos/tax.py`). Pure integer-cent math so offline totals
 * match the server exactly. Semantics:
 * - BULLION is taxable iff the rule applies it and the bullion subtotal is below `min_threshold_usd` (0 = none).
 * - NUMISMATIC / CURRENCY follow `applies_to_numismatics` / `applies_to_currency`; OTHER is always taxable.
 * - A valid resale certificate or a fully exempt state zeroes everything.
 * - The trade-in credit reduces the taxable base proportionally across taxable lines.
 */
import { centsToString, divRoundHalfUp, parseCents, parseScaled } from "./posMoney";

export type TaxClass = "BULLION" | "NUMISMATIC" | "CURRENCY" | "OTHER";
export const TAX_CLASSES: TaxClass[] = ["BULLION", "NUMISMATIC", "CURRENCY", "OTHER"];

export interface StateTaxRule {
  state_code: string;
  state_name?: string;
  is_fully_exempt: boolean;
  min_threshold_usd: string;
  applies_to_bullion: boolean;
  applies_to_numismatics: boolean;
  applies_to_currency: boolean;
}

export interface TaxLineInput {
  tax_class: TaxClass | string;
  amount: string | number;
}

export interface TaxOptions {
  rule: StateTaxRule | null;
  /** Percent, e.g. `8.25`. */
  localRatePct: string | number;
  tradeInCredit?: string | number;
  resaleExempt?: boolean;
}

export interface TaxResult {
  taxableCents: number;
  taxCents: number;
  exemptReason: string;
  bullionSubtotalCents: number;
  classTaxable: Record<TaxClass, boolean>;
}

export function computeTax(lines: TaxLineInput[], opts: TaxOptions): TaxResult {
  const totals: Record<TaxClass, number> = { BULLION: 0, NUMISMATIC: 0, CURRENCY: 0, OTHER: 0 };
  for (const ln of lines) {
    const cls = (TAX_CLASSES as string[]).includes(ln.tax_class) ? (ln.tax_class as TaxClass) : "NUMISMATIC";
    totals[cls] += parseCents(ln.amount);
  }
  const subtotal = TAX_CLASSES.reduce((sum, c) => sum + totals[c], 0);
  const bullionSub = totals.BULLION;
  const all = (v: boolean): Record<TaxClass, boolean> => ({ BULLION: v, NUMISMATIC: v, CURRENCY: v, OTHER: v });

  let exemptReason = "";
  let classTaxable = all(true);
  const rule = opts.rule;
  if (opts.resaleExempt) {
    exemptReason = "RESALE_CERTIFICATE";
    classTaxable = all(false);
  } else if (rule) {
    if (rule.is_fully_exempt) {
      exemptReason = "NO_STATE_SALES_TAX";
      classTaxable = all(false);
    } else {
      const threshold = parseCents(rule.min_threshold_usd);
      const bullionOk = rule.applies_to_bullion && !(threshold > 0 && bullionSub >= threshold);
      classTaxable = {
        BULLION: bullionOk,
        NUMISMATIC: rule.applies_to_numismatics,
        CURRENCY: rule.applies_to_currency,
        OTHER: true,
      };
      if (bullionSub > 0 && !bullionOk) {
        exemptReason = rule.applies_to_bullion ? "BULLION_THRESHOLD" : "BULLION_EXEMPT";
      }
    }
  }

  let taxable = TAX_CLASSES.filter((c) => classTaxable[c]).reduce((sum, c) => sum + totals[c], 0);
  const credit = parseCents(opts.tradeInCredit ?? 0);
  if (taxable && subtotal && credit) {
    taxable = Math.max(0, taxable - divRoundHalfUp(credit * taxable, subtotal));
  }
  const rate = parseScaled(opts.localRatePct, 4); // ten-thousandths of a percent
  const taxCents = divRoundHalfUp(taxable * rate, 1_000_000);
  return { taxableCents: taxable, taxCents, exemptReason, bullionSubtotalCents: bullionSub, classTaxable };
}

export interface SaleTotals {
  subtotalCents: number;
  taxCents: number;
  surchargeCents: number;
  tradeInCents: number;
  totalCents: number;
  exemptReason: string;
}

export interface SaleOptions extends TaxOptions {
  cardAmount?: string | number;
  surchargePct?: string | number;
}

/** Cart totals: `total = subtotal - trade-in + tax + surcharge`, surcharge applying to the card tender only. */
export function computeSale(lines: TaxLineInput[], opts: SaleOptions): SaleTotals {
  const tax = computeTax(lines, opts);
  const subtotalCents = lines.reduce((sum, ln) => sum + parseCents(ln.amount), 0);
  const tradeInCents = parseCents(opts.tradeInCredit ?? 0);
  const surchargeCents = divRoundHalfUp(
    parseCents(opts.cardAmount ?? 0) * parseScaled(opts.surchargePct ?? 0, 2),
    10_000
  );
  return {
    subtotalCents,
    taxCents: tax.taxCents,
    surchargeCents,
    tradeInCents,
    totalCents: subtotalCents - tradeInCents + tax.taxCents + surchargeCents,
    exemptReason: tax.exemptReason,
  };
}

export function ruleForState(rules: StateTaxRule[], state: string | undefined | null): StateTaxRule | null {
  const code = (state ?? "").toUpperCase();
  return rules.find((r) => r.state_code === code) ?? null;
}

export { centsToString };
