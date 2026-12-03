import { useCallback, useEffect, useMemo, useState, type FormEvent } from "react";
import { CloudOff, Printer, RefreshCw, Trash2 } from "lucide-react";
import { useToast } from "../ToastProvider";
import {
  TENDER_METHODS,
  posApi,
  type PosCatalogItem,
  type PosSettings,
  type PosSyncTransaction,
  type TenderMethod,
} from "../../lib/posApi";
import { centsToString, formatUsd, parseCents } from "../../lib/posMoney";
import {
  enqueueSale,
  listQueuedSales,
  markCachedItemsSold,
  syncQueuedSales,
  type QueuedSale,
  type ReceiptSnapshot,
  type StaffSession,
} from "../../lib/posOffline";
import { renderReceiptHtml } from "../../lib/posReceipt";
import { computeSale, ruleForState, type StateTaxRule, type TaxClass } from "../../lib/posTax";
import { saveBlob } from "../../lib/dealerApi";
import { CameraScanButton } from "./CameraScanButton";
import { BTN, BTN_SECONDARY, BTN_DANGER, FIELD, Section, errorMessage, newClientTxId, printHtml } from "./posUi";

interface CartLine {
  key: string;
  itemId: string | null;
  sku: string;
  description: string;
  quantity: number;
  maxQuantity: number;
  unitPrice: string;
  listPrice: string;
  taxClass: TaxClass;
}

interface TenderRow {
  key: string;
  method: TenderMethod;
  amount: string;
}

interface Props {
  workspaceId: string;
  online: boolean;
  settings: PosSettings;
  rules: StateTaxRule[];
  catalog: PosCatalogItem[];
  session: StaffSession | null;
  onQueueChanged: () => void;
  onCatalogChanged: () => void;
}

const STATUS_STYLES: Record<string, string> = {
  PENDING: "bg-amber-500/15 text-amber-300",
  SYNCED: "bg-emerald-500/15 text-emerald-300",
  CONFLICT: "bg-red-500/15 text-red-300",
  HELD: "bg-red-500/15 text-red-300",
  REJECTED: "bg-red-500/15 text-red-300",
};

let keyCounter = 0;
const nextKey = () => `k${(keyCounter += 1)}`;

function safeCents(value: string): number {
  try {
    return parseCents(value || "0");
  } catch {
    return 0;
  }
}

export function PosRegister({
  workspaceId,
  online,
  settings,
  rules,
  catalog,
  session,
  onQueueChanged,
  onCatalogChanged,
}: Props) {
  const toast = useToast();
  const [scan, setScan] = useState("");
  const [cart, setCart] = useState<CartLine[]>([]);
  const [tradeIn, setTradeIn] = useState("");
  const [stateCode, setStateCode] = useState(settings.default_state_code);
  const [resale, setResale] = useState(false);
  const [tenders, setTenders] = useState<TenderRow[]>([]);
  const [misc, setMisc] = useState({ description: "", price: "", taxClass: "OTHER" as TaxClass });
  const [queue, setQueue] = useState<QueuedSale[]>([]);
  const [overrideReason, setOverrideReason] = useState("");
  const [receipt, setReceipt] = useState<ReceiptSnapshot | null>(null);
  const [busy, setBusy] = useState(false);

  const refreshQueue = useCallback(async () => {
    setQueue((await listQueuedSales(workspaceId)).reverse());
    onQueueChanged();
  }, [workspaceId, onQueueChanged]);

  useEffect(() => {
    void refreshQueue();
  }, [refreshQueue]);

  const rule = ruleForState(rules, stateCode);
  const taxLines = cart.map((l) => ({
    tax_class: l.taxClass,
    amount: centsToString(safeCents(l.unitPrice) * l.quantity),
  }));
  const cardAmount = tenders
    .filter((t) => t.method === "CARD")
    .reduce((sum, t) => sum + safeCents(t.amount), 0);
  const totals = useMemo(
    () =>
      computeSale(taxLines, {
        rule,
        localRatePct: settings.local_tax_rate || "0",
        tradeInCredit: centsToString(safeCents(tradeIn)),
        resaleExempt: resale,
        cardAmount: centsToString(cardAmount),
        surchargePct: settings.card_surcharge_pct || "0",
      }),
    [JSON.stringify(taxLines), rule, settings.local_tax_rate, settings.card_surcharge_pct, tradeIn, resale, cardAmount]
  );
  const dueCents = totals.subtotalCents - totals.tradeInCents + totals.taxCents;
  const tenderedCents = tenders.reduce((sum, t) => sum + safeCents(t.amount), 0);
  const remaining = dueCents - tenderedCents;

  function addCatalogItem(item: PosCatalogItem) {
    if (item.hold_until && Date.parse(item.hold_until) > Date.now()) {
      toast.error(`"${item.title}" is under a police hold until ${new Date(item.hold_until).toLocaleDateString()}.`);
      return;
    }
    const existing = cart.find((l) => l.itemId === item.id);
    if (existing) {
      if (existing.quantity >= existing.maxQuantity) {
        toast.info(`Only ${existing.maxQuantity} of "${item.title}" in stock.`);
        return;
      }
      setCart(cart.map((l) => (l.key === existing.key ? { ...l, quantity: l.quantity + 1 } : l)));
      return;
    }
    setCart([
      ...cart,
      {
        key: nextKey(),
        itemId: item.id,
        sku: item.sku,
        description: item.title,
        quantity: 1,
        maxQuantity: item.quantity,
        unitPrice: item.price,
        listPrice: item.price,
        taxClass: item.tax_class,
      },
    ]);
  }

  const resolveCode = useCallback(
    async (raw: string) => {
      const code = raw.trim();
      if (!code) return;
      const lower = code.toLowerCase();
      const local = catalog.find(
        (i) =>
          i.sku.toLowerCase() === lower ||
          i.id === code ||
          (i.cert_number && i.cert_number.toLowerCase() === lower) ||
          (i.serial_number && i.serial_number.toLowerCase() === lower)
      );
      if (local) {
        addCatalogItem(local);
        return;
      }
      if (online) {
        try {
          const found = await posApi.lookup(code);
          if (found.length > 0) {
            addCatalogItem(found[0]);
            return;
          }
        } catch (err) {
          toast.error(errorMessage(err, "Lookup failed."));
          return;
        }
      }
      toast.error(`No sellable item matches "${code}"${online ? "" : " in the offline catalog"}.`);
    },
    [catalog, online, cart]
  );

  function submitScan(e: FormEvent) {
    e.preventDefault();
    void resolveCode(scan);
    setScan("");
  }

  function addMisc(e: FormEvent) {
    e.preventDefault();
    if (!misc.description.trim() || safeCents(misc.price) <= 0) {
      toast.error("Enter a description and a price greater than $0.");
      return;
    }
    const price = centsToString(safeCents(misc.price));
    setCart([
      ...cart,
      {
        key: nextKey(),
        itemId: null,
        sku: "",
        description: misc.description.trim(),
        quantity: 1,
        maxQuantity: 999,
        unitPrice: price,
        listPrice: price,
        taxClass: misc.taxClass,
      },
    ]);
    setMisc({ description: "", price: "", taxClass: misc.taxClass });
  }

  function patchLine(key: string, patch: Partial<CartLine>) {
    setCart(cart.map((l) => (l.key === key ? { ...l, ...patch } : l)));
  }

  function patchTender(key: string, patch: Partial<TenderRow>) {
    setTenders(tenders.map((t) => (t.key === key ? { ...t, ...patch } : t)));
  }

  function fillRemaining(method: TenderMethod) {
    setTenders([
      ...tenders,
      { key: nextKey(), method, amount: remaining > 0 ? centsToString(remaining) : "" },
    ]);
  }

  async function completeSale() {
    if (cart.length === 0) {
      toast.error("Add at least one item to the cart.");
      return;
    }
    if (totals.tradeInCents > totals.subtotalCents) {
      toast.error("Trade-in credit cannot exceed the subtotal.");
      return;
    }
    if (tenders.length === 0 || tenderedCents !== dueCents) {
      toast.error(`Tenders must add up to ${formatUsd(centsToString(dueCents))} (before card surcharge).`);
      return;
    }
    setBusy(true);
    try {
      const createdAt = new Date().toISOString();
      const clientTxId = newClientTxId();
      const payload: PosSyncTransaction = {
        client_tx_id: clientTxId,
        staff_token: session?.token,
        state_code: stateCode,
        lines: cart.map((l) => ({
          item_id: l.itemId,
          sku: l.sku,
          description: l.description,
          quantity: l.quantity,
          unit_price: centsToString(safeCents(l.unitPrice)),
          list_price: l.listPrice,
          tax_class: l.taxClass,
        })),
        tenders: tenders.map((t) => ({ method: t.method, amount: centsToString(safeCents(t.amount)) })),
        trade_in_credit: centsToString(totals.tradeInCents),
        tax_amount: centsToString(totals.taxCents),
        surcharge_amount: centsToString(totals.surchargeCents),
        total: centsToString(totals.totalCents),
        resale_exempt: resale,
        offline: !online,
        occurred_at: createdAt,
      };
      const snapshot: ReceiptSnapshot = {
        shopName: settings.shop_name,
        footer: settings.receipt_footer,
        stateCode,
        staffName: session?.displayName ?? "",
        lines: payload.lines.map((l) => ({
          description: l.description,
          quantity: l.quantity,
          lineTotal: centsToString(safeCents(l.unit_price) * l.quantity),
        })),
        subtotal: centsToString(totals.subtotalCents),
        tradeIn: payload.trade_in_credit,
        tax: payload.tax_amount,
        surcharge: payload.surcharge_amount,
        total: payload.total,
        tenders: payload.tenders,
        createdAt,
      };
      await enqueueSale({
        id: clientTxId,
        workspaceId,
        status: "PENDING",
        payload,
        receipt: snapshot,
        createdAt,
      });
      await markCachedItemsSold(
        workspaceId,
        payload.lines.filter((l) => l.item_id).map((l) => ({ item_id: l.item_id as string, quantity: l.quantity }))
      );
      setReceipt(snapshot);
      setCart([]);
      setTenders([]);
      setTradeIn("");
      setResale(false);
      onCatalogChanged();
      await refreshQueue();
      if (online) await syncNow();
      else toast.info("Offline: sale saved on this device and will sync when you reconnect.");
    } finally {
      setBusy(false);
    }
  }

  async function syncNow(reason?: string) {
    const summary = await syncQueuedSales(workspaceId, { overrideReason: reason });
    await refreshQueue();
    if (summary.offline) {
      toast.info("Still offline. Queued sales are safe on this device.");
    } else if (summary.error) {
      toast.error(summary.error);
    } else if (summary.attempted > 0) {
      const parts = [`${summary.synced} synced`];
      if (summary.conflicts) parts.push(`${summary.conflicts} need manager review`);
      if (summary.held) parts.push(`${summary.held} blocked by a police hold`);
      if (summary.rejected) parts.push(`${summary.rejected} rejected`);
      (summary.conflicts || summary.held || summary.rejected ? toast.error : toast.success)(
        `Sync complete: ${parts.join(", ")}.`
      );
    }
  }

  function printReceipt(r: ReceiptSnapshot) {
    if (!printHtml(renderReceiptHtml(r))) toast.error("Allow pop-ups to print the receipt.");
  }

  async function downloadReceiptPdf(sale: QueuedSale) {
    try {
      saveBlob(`receipt-${sale.id.slice(0, 8)}.pdf`, await posApi.receiptPdf(sale.serverTransactionId as string));
    } catch (err) {
      toast.error(errorMessage(err, "Could not download the receipt."));
    }
  }

  const pending = queue.filter((s) => s.status === "PENDING" || s.status === "HELD").length;
  const states = rules.map((r) => r.state_code);

  return (
    <div className="grid gap-4 lg:grid-cols-[1fr_22rem]">
      <div className="space-y-4">
        <Section
          title="Scan to cart"
          aside={
            !online ? (
              <span className="inline-flex items-center gap-1 text-xs text-amber-300">
                <CloudOff className="h-3.5 w-3.5" /> Offline mode
              </span>
            ) : undefined
          }
        >
          <form onSubmit={submitScan} className="flex flex-wrap gap-2 items-center">
            <input
              aria-label="Scan SKU, QR or barcode"
              className={`${FIELD} flex-1 min-w-[12rem]`}
              placeholder="Scan or type SKU / cert #"
              autoFocus
              value={scan}
              onChange={(e) => setScan(e.target.value)}
            />
            <button type="submit" className={BTN}>
              Add
            </button>
            <CameraScanButton onCode={(code) => void resolveCode(code)} />
          </form>
          <form onSubmit={addMisc} className="flex flex-wrap gap-2 items-center">
            <input
              aria-label="Misc description"
              className={`${FIELD} flex-1 min-w-[10rem]`}
              placeholder="Misc line (e.g. supplies)"
              value={misc.description}
              onChange={(e) => setMisc({ ...misc, description: e.target.value })}
            />
            <input
              aria-label="Misc price"
              className={`${FIELD} w-28`}
              inputMode="decimal"
              placeholder="Price"
              value={misc.price}
              onChange={(e) => setMisc({ ...misc, price: e.target.value })}
            />
            <select
              aria-label="Misc tax class"
              className={`${FIELD} w-36`}
              value={misc.taxClass}
              onChange={(e) => setMisc({ ...misc, taxClass: e.target.value as TaxClass })}
            >
              {["OTHER", "BULLION", "NUMISMATIC", "CURRENCY"].map((c) => (
                <option key={c}>{c}</option>
              ))}
            </select>
            <button type="submit" className={BTN_SECONDARY}>
              Add misc
            </button>
          </form>
        </Section>

        <Section title={`Cart (${cart.length})`}>
          {cart.length === 0 ? (
            <p className="text-xs text-slate-500">Scan an item to begin a sale.</p>
          ) : (
            <ul className="divide-y divide-slate-800">
              {cart.map((l) => (
                <li key={l.key} className="py-2 flex flex-wrap items-center gap-2 text-sm">
                  <div className="flex-1 min-w-[10rem]">
                    <div className="text-slate-100">{l.description}</div>
                    <div className="text-[11px] text-slate-500">
                      {l.sku || "misc"} · {l.taxClass}
                      {l.unitPrice !== l.listPrice && (
                        <span className="text-amber-300"> · override from {formatUsd(l.listPrice)}</span>
                      )}
                    </div>
                  </div>
                  <input
                    aria-label={`Quantity for ${l.description}`}
                    type="number"
                    min={1}
                    max={l.maxQuantity}
                    className={`${FIELD} w-16`}
                    value={l.quantity}
                    onChange={(e) =>
                      patchLine(l.key, {
                        quantity: Math.max(1, Math.min(l.maxQuantity, Math.trunc(Number(e.target.value)) || 1)),
                      })
                    }
                  />
                  <input
                    aria-label={`Price for ${l.description}`}
                    inputMode="decimal"
                    className={`${FIELD} w-28`}
                    value={l.unitPrice}
                    onChange={(e) => patchLine(l.key, { unitPrice: e.target.value })}
                  />
                  <button
                    type="button"
                    aria-label={`Remove ${l.description}`}
                    className={BTN_DANGER}
                    onClick={() => setCart(cart.filter((x) => x.key !== l.key))}
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </li>
              ))}
            </ul>
          )}
        </Section>

        <Section title="Recent sales" aside={
          <button type="button" className={BTN_SECONDARY} disabled={!online || busy} onClick={() => void syncNow()}>
            <RefreshCw className="inline h-3.5 w-3.5 mr-1" />
            Sync now{pending ? ` (${pending})` : ""}
          </button>
        }>
          {queue.length === 0 ? (
            <p className="text-xs text-slate-500">No sales on this device yet.</p>
          ) : (
            <ul className="space-y-2">
              {queue.slice(0, 15).map((s) => (
                <li key={s.id} className="flex flex-wrap items-center gap-2 text-xs">
                  <span className={`px-2 py-0.5 rounded-full ${STATUS_STYLES[s.status]}`}>{s.status}</span>
                  <span className="text-slate-200 font-medium">{formatUsd(s.receipt.total)}</span>
                  <span className="text-slate-500">{new Date(s.createdAt).toLocaleTimeString()}</span>
                  {s.flags && s.flags.length > 0 && <span className="text-amber-300">{s.flags.join(", ")}</span>}
                  {s.detail && <span className="text-red-300">{s.detail}</span>}
                  <button type="button" className={BTN_SECONDARY} onClick={() => printReceipt(s.receipt)}>
                    <Printer className="inline h-3 w-3 mr-1" />
                    Receipt
                  </button>
                  {s.serverTransactionId && (
                    <button type="button" className={BTN_SECONDARY} onClick={() => void downloadReceiptPdf(s)}>
                      PDF
                    </button>
                  )}
                </li>
              ))}
            </ul>
          )}
          {queue.some((s) => s.status === "HELD") && (
            <div className="flex gap-2 items-center pt-1">
              <input
                aria-label="Owner override reason"
                className={FIELD}
                placeholder="Owner override reason for police-hold items"
                value={overrideReason}
                onChange={(e) => setOverrideReason(e.target.value)}
              />
              <button
                type="button"
                className={BTN}
                disabled={!overrideReason.trim() || !online}
                onClick={() => void syncNow(overrideReason.trim())}
              >
                Retry with override
              </button>
            </div>
          )}
        </Section>
      </div>

      <aside className="space-y-4" aria-label="Checkout">
        <Section title="Checkout">
          <div className="grid grid-cols-2 gap-2">
            <label className="text-[11px] text-slate-400 space-y-1">
              State
              <select aria-label="Sale state" className={FIELD} value={stateCode} onChange={(e) => setStateCode(e.target.value)}>
                <option value="">None</option>
                {states.map((c) => (
                  <option key={c}>{c}</option>
                ))}
              </select>
            </label>
            <label className="text-[11px] text-slate-400 space-y-1">
              Trade-in credit
              <input
                aria-label="Trade-in credit"
                inputMode="decimal"
                className={FIELD}
                placeholder="0.00"
                value={tradeIn}
                onChange={(e) => setTradeIn(e.target.value)}
              />
            </label>
          </div>
          <label className="flex items-center gap-2 text-xs text-slate-300">
            <input type="checkbox" checked={resale} onChange={(e) => setResale(e.target.checked)} />
            Resale certificate on file (verified on sync)
          </label>
          <dl className="text-sm space-y-1">
            <Row label="Subtotal" value={centsToString(totals.subtotalCents)} />
            {totals.tradeInCents > 0 && <Row label="Trade-in" value={`-${centsToString(totals.tradeInCents)}`} />}
            <Row
              label={`Tax${totals.exemptReason ? ` (${totals.exemptReason.replace(/_/g, " ").toLowerCase()})` : ""}`}
              value={centsToString(totals.taxCents)}
            />
            {totals.surchargeCents > 0 && <Row label="Card surcharge" value={centsToString(totals.surchargeCents)} />}
            <Row label="Total" value={centsToString(totals.totalCents)} bold />
          </dl>
        </Section>

        <Section title="Split tender">
          <ul className="space-y-2">
            {tenders.map((t) => (
              <li key={t.key} className="flex gap-2">
                <select
                  aria-label="Tender method"
                  className={`${FIELD} w-28`}
                  value={t.method}
                  onChange={(e) => patchTender(t.key, { method: e.target.value as TenderMethod })}
                >
                  {TENDER_METHODS.map((m) => (
                    <option key={m}>{m}</option>
                  ))}
                </select>
                <input
                  aria-label={`${t.method} amount`}
                  inputMode="decimal"
                  className={FIELD}
                  value={t.amount}
                  onChange={(e) => patchTender(t.key, { amount: e.target.value })}
                />
                <button
                  type="button"
                  aria-label={`Remove ${t.method} tender`}
                  className={BTN_DANGER}
                  onClick={() => setTenders(tenders.filter((x) => x.key !== t.key))}
                >
                  <Trash2 className="h-3.5 w-3.5" />
                </button>
              </li>
            ))}
          </ul>
          <div className="flex flex-wrap gap-1">
            {TENDER_METHODS.map((m) => (
              <button key={m} type="button" className={BTN_SECONDARY} onClick={() => fillRemaining(m)}>
                + {m.charAt(0) + m.slice(1).toLowerCase()}
              </button>
            ))}
          </div>
          <p className={`text-xs ${remaining === 0 && dueCents > 0 ? "text-emerald-300" : "text-slate-400"}`}>
            Remaining: {formatUsd(centsToString(remaining))}
            {totals.surchargeCents > 0 && (
              <> · Card charged {formatUsd(centsToString(cardAmount + totals.surchargeCents))} incl. surcharge</>
            )}
          </p>
          <button type="button" className={`${BTN} w-full py-2`} disabled={busy} onClick={() => void completeSale()}>
            Complete sale
          </button>
        </Section>
      </aside>

      {receipt && (
        <div role="dialog" aria-label="Sale complete" className="lg:col-span-2 p-4 rounded-2xl bg-emerald-500/10 border border-emerald-500/30 flex flex-wrap items-center gap-3 text-sm">
          <span className="font-semibold text-emerald-300">Sale complete: {formatUsd(receipt.total)}</span>
          <button type="button" className={BTN} onClick={() => printReceipt(receipt)}>
            Print receipt
          </button>
          <button type="button" className={BTN_SECONDARY} onClick={() => setReceipt(null)}>
            New sale
          </button>
        </div>
      )}
    </div>
  );
}

function Row({ label, value, bold = false }: { label: string; value: string; bold?: boolean }) {
  return (
    <div className={`flex justify-between ${bold ? "font-semibold text-slate-100" : "text-slate-300"}`}>
      <dt>{label}</dt>
      <dd>{formatUsd(value)}</dd>
    </div>
  );
}
