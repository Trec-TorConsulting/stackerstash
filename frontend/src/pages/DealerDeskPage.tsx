import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Briefcase, Lock, Plus, Search, ShieldCheck, X } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/ToastProvider";
import { ApiError, api, type PlanSummary, type WantListMatch } from "../lib/api";
import {
  dealerApi,
  formatMoney,
  isOwnedInventory,
  notifyWantListMatches,
  saveBlob,
  type BuyDeskCalculation,
  type BuyLineInput,
  type BuyLineKind,
  type Consignment,
  type DealerCustomer,
  type DealerSettings,
} from "../lib/dealerApi";

const FIELD = "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";
const BTN =
  "px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-40";
const BTN_SECONDARY =
  "px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium disabled:opacity-40";

type TabKey = "buy" | "consignments" | "memos" | "customers" | "wants" | "settings";

const TABS: Array<[TabKey, string]> = [
  ["buy", "Buy Desk"],
  ["consignments", "Consignments"],
  ["memos", "Memos"],
  ["customers", "Customers"],
  ["wants", "Want Lists"],
  ["settings", "Settings"],
];

const CUSTOMER_TYPES = ["BUYER", "SELLER", "CONSIGNOR", "WHOLESALE"] as const;
const PAYMENT_METHODS = ["CASH", "CHECK", "WIRE", "ZELLE", "STORE_CREDIT"] as const;

const LINE_FIELDS: Record<BuyLineKind, Array<[keyof BuyLineInput, string]>> = {
  SCRAP_GOLD: [
    ["karat", "Karat"],
    ["weight_g", "Weight (g)"],
  ],
  STERLING: [["weight_g", "Weight (g)"]],
  JUNK_SILVER: [
    ["silver_type", "Silver % (90/40/35)"],
    ["face_value", "Face value ($)"],
    ["x_face", "x Face"],
  ],
  BULLION: [
    ["metal_type", "Metal (GOLD/SILVER/PLATINUM)"],
    ["weight_value", "Weight (ozt)"],
    ["purity", "Purity"],
  ],
  SLAB: [
    ["title", "Title"],
    ["bid_value", "Bid ($)"],
    ["grading_service", "Service"],
    ["grade", "Grade"],
  ],
};

const KIND_LABELS: Record<BuyLineKind, string> = {
  SCRAP_GOLD: "Scrap gold",
  STERLING: "Sterling",
  JUNK_SILVER: "Junk silver",
  BULLION: "Bullion",
  SLAB: "Slab",
};

const CONSIGNMENT_STATUS_BADGE: Record<string, string> = {
  ACTIVE: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  PENDING_SETTLEMENT: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  SETTLED: "bg-emerald-500/15 text-emerald-300 border-emerald-500/30",
  RETURNED: "bg-slate-800 text-slate-300 border-slate-700",
};

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function Section({ title, subtitle, children }: { title: string; subtitle?: string; children: ReactNode }) {
  return (
    <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-3">
      <div>
        <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
        {subtitle && <p className="text-xs text-slate-400 mt-0.5">{subtitle}</p>}
      </div>
      {children}
    </section>
  );
}

function UpgradeNotice({ requiredTier = "DEALER_PRO" }: { requiredTier?: string }) {
  return (
    <div
      role="status"
      className="p-6 rounded-2xl bg-slate-900 border border-violet-500/30 text-sm text-slate-300 space-y-3"
    >
      <div className="flex items-center gap-2 font-semibold text-violet-300">
        <Lock className="h-4 w-4" /> Dealer Pro required
      </div>
      <p>
        The Dealer Desk (Buy Desk, consignments, memos, CRM, and want lists) is part of the{" "}
        {requiredTier === "DEALER_PRO" ? "Dealer Pro" : requiredTier} plan.
      </p>
      <Link to="/settings#billing" className={`${BTN} inline-block`}>
        View plans
      </Link>
    </div>
  );
}

function Modal({ title, onClose, children }: { title: string; onClose: () => void; children: ReactNode }) {
  return (
    <div className="fixed inset-0 z-50 bg-slate-950/80 flex items-center justify-center p-4">
      <div className="w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-800 p-5 space-y-4 max-h-[90vh] overflow-y-auto">
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-base font-semibold text-slate-100">{title}</h3>
          <button
            type="button"
            aria-label="Close modal"
            onClick={onClose}
            className="text-slate-400 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {children}
      </div>
    </div>
  );
}

function useCustomers() {
  return useQuery({ queryKey: ["dealer", "customers"], queryFn: () => dealerApi.listCustomers() });
}

function CustomerSelect({
  value,
  onChange,
  label = "Customer",
}: {
  value: string;
  onChange: (v: string) => void;
  label?: string;
}) {
  const customers = useCustomers();
  return (
    <select aria-label={label} className={FIELD} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">{label}...</option>
      {(customers.data ?? []).map((c) => (
        <option key={c.id} value={c.id}>
          {c.name}
        </option>
      ))}
    </select>
  );
}

function QuickAddCustomerModal({
  title,
  defaultType,
  onCreated,
  onClose,
}: {
  title: string;
  defaultType: string;
  onCreated: (customer: DealerCustomer) => void;
  onClose: () => void;
}) {
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [customerType, setCustomerType] = useState(defaultType);
  const [notes, setNotes] = useState("");

  const createMut = useMutation({
    mutationFn: () =>
      dealerApi.createCustomer({
        name: name.trim(),
        phone: phone.trim(),
        email: email.trim(),
        customer_type: customerType,
        ...(notes.trim() ? { notes: notes.trim() } : {}),
      }),
    onSuccess: (created) => {
      toast.success(`Added ${created.name}.`);
      void qc.invalidateQueries({ queryKey: ["dealer", "customers"] });
      onCreated(created);
      onClose();
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to add customer.")),
  });

  return (
    <Modal title={title} onClose={onClose}>
      <div className="space-y-3">
        <input
          aria-label="Quick add name"
          placeholder="Full name or business"
          className={FIELD}
          value={name}
          onChange={(e) => setName(e.target.value)}
        />
        <div className="grid grid-cols-2 gap-2">
          <input
            aria-label="Quick add phone"
            placeholder="Phone"
            className={FIELD}
            value={phone}
            onChange={(e) => setPhone(e.target.value)}
          />
          <input
            aria-label="Quick add email"
            placeholder="Email"
            className={FIELD}
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </div>
        <select
          aria-label="Quick add type"
          className={FIELD}
          value={customerType}
          onChange={(e) => setCustomerType(e.target.value)}
        >
          {CUSTOMER_TYPES.map((t) => (
            <option key={t} value={t}>
              {t}
            </option>
          ))}
        </select>
        <input
          aria-label="Quick add notes"
          placeholder="Notes (optional)"
          className={FIELD}
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
        />
        <div className="flex justify-end gap-2">
          <button type="button" className={BTN_SECONDARY} onClick={onClose}>
            Cancel
          </button>
          <button
            type="button"
            className={BTN}
            disabled={!name.trim() || createMut.isPending}
            onClick={() => createMut.mutate()}
          >
            Save &amp; select
          </button>
        </div>
      </div>
    </Modal>
  );
}

function ItemSelect({ value, onChange }: { value: string; onChange: (v: string) => void }) {
  const items = useQuery({
    queryKey: ["dealer", "owned-items"],
    queryFn: () => api.getItems({ ownership_type: "OWNED" }),
  });
  return (
    <select aria-label="Vault item" className={FIELD} value={value} onChange={(e) => onChange(e.target.value)}>
      <option value="">Vault item...</option>
      {(items.data ?? []).filter(isOwnedInventory).map((it) => (
        <option key={it.id} value={it.id}>
          {it.title}
        </option>
      ))}
    </select>
  );
}

/** Surface a plan gate (402) from any Dealer query as an upgrade card instead of a raw error. */
function gateFrom(error: unknown): string | null {
  if (error instanceof ApiError && (error.status === 402 || error.code === "PLAN_LIMIT_REACHED")) {
    return error.required_tier || "DEALER_PRO";
  }
  return null;
}

function AlertsBanner() {
  const alerts = useQuery({ queryKey: ["dealer", "alerts"], queryFn: () => dealerApi.listAlerts() });
  const rows = alerts.data ?? [];
  if (rows.length === 0) return null;
  return (
    <div role="alert" className="p-3 rounded-xl bg-amber-500/10 border border-amber-500/30 text-xs space-y-1">
      <div className="flex items-center gap-2 font-semibold text-amber-300">
        <AlertTriangle className="h-4 w-4" /> {rows.length} item{rows.length === 1 ? "" : "s"} need attention
      </div>
      <ul className="list-disc pl-5 text-amber-100/90">
        {rows.map((a) => (
          <li key={`${a.code}-${a.ref_id}`}>{a.message}</li>
        ))}
      </ul>
    </div>
  );
}

function DealerKpiStrip() {
  const tickets = useQuery({ queryKey: ["dealer", "tickets"], queryFn: () => dealerApi.listBuyTickets() });
  const consignments = useQuery({ queryKey: ["dealer", "consignments"], queryFn: () => dealerApi.listConsignments() });
  const memos = useQuery({ queryKey: ["dealer", "memos"], queryFn: () => dealerApi.listMemos() });
  const customers = useCustomers();
  const wants = useQuery({ queryKey: ["dealer", "wants"], queryFn: () => dealerApi.listWantLists() });

  const ticketRows = tickets.data ?? [];
  const buyTotal = ticketRows.reduce((acc, t) => acc + (Number(t.total_payout) || 0), 0);
  const consRows = consignments.data ?? [];
  const activeCons = consRows.filter((c) => c.status === "ACTIVE").length;
  const dueTotal = consRows
    .filter((c) => c.status === "PENDING_SETTLEMENT")
    .reduce((acc, c) => acc + (Number(c.net_due_consignor) || 0), 0);
  const memoRows = memos.data ?? [];
  const outMemos = memoRows.filter((m) => m.status === "OUT").length;
  const overdueMemos = memoRows.filter((m) => m.status === "OUT" && m.is_overdue).length;
  const activeWants = (wants.data ?? []).filter((w) => w.is_active).length;

  return (
    <div className="grid grid-cols-2 lg:grid-cols-4 gap-3" aria-label="Dealer KPI summary">
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5 space-y-0.5">
        <p className="text-[11px] uppercase tracking-wide text-slate-400">Buy Volume</p>
        <p className="text-xl font-semibold text-slate-100 tabular-nums">{formatMoney(buyTotal)}</p>
        <p className="text-xs text-slate-500">{ticketRows.length} ticket{ticketRows.length === 1 ? "" : "s"}</p>
      </div>
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5 space-y-0.5">
        <p className="text-[11px] uppercase tracking-wide text-slate-400">Active Consignments</p>
        <p className="text-xl font-semibold text-sky-300 tabular-nums">{activeCons}</p>
        <p className="text-xs text-slate-500">{formatMoney(dueTotal)} pending payout</p>
      </div>
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5 space-y-0.5">
        <p className="text-[11px] uppercase tracking-wide text-slate-400">Open Memos</p>
        <p className={`text-xl font-semibold tabular-nums ${overdueMemos > 0 ? "text-rose-300" : "text-slate-100"}`}>
          {outMemos}
        </p>
        <p className="text-xs text-slate-500">{overdueMemos} overdue</p>
      </div>
      <div className="rounded-2xl border border-slate-800 bg-slate-900/60 p-3.5 space-y-0.5">
        <p className="text-[11px] uppercase tracking-wide text-slate-400">CRM &amp; Want Lists</p>
        <p className="text-xl font-semibold text-emerald-300 tabular-nums">{(customers.data ?? []).length}</p>
        <p className="text-xs text-slate-500">{activeWants} active want{activeWants === 1 ? "" : "s"}</p>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// Buy Desk
// ---------------------------------------------------------------------------

type DraftLine = { kind: BuyLineKind; values: Record<string, string> };

function toLineInput(line: DraftLine): BuyLineInput {
  const out: Record<string, unknown> = { kind: line.kind };
  for (const [key, value] of Object.entries(line.values)) {
    if (value.trim() === "") continue;
    out[key] = key === "karat" ? Number(value) : value.trim();
  }
  return out as unknown as BuyLineInput;
}

function BuyDeskTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const [lines, setLines] = useState<DraftLine[]>([{ kind: "SCRAP_GOLD", values: {} }]);
  const [sellerName, setSellerName] = useState("");
  const [sellerPhone, setSellerPhone] = useState("");
  const [holdDays, setHoldDays] = useState("");
  const [tradeInOffset, setTradeInOffset] = useState("");
  const [paymentMethod, setPaymentMethod] = useState("");
  const [dlLast4, setDlLast4] = useState("");
  const [ticketNotes, setTicketNotes] = useState("");
  const [barcodeRaw, setBarcodeRaw] = useState("");
  const [preview, setPreview] = useState<BuyDeskCalculation | null>(null);
  const [holdTarget, setHoldTarget] = useState<{ itemId: string; label: string } | null>(null);
  const [holdReason, setHoldReason] = useState("");

  const tickets = useQuery({ queryKey: ["dealer", "tickets"], queryFn: () => dealerApi.listBuyTickets() });

  const calcMut = useMutation({
    mutationFn: () =>
      dealerApi.calculate({
        lines: lines.map(toLineInput),
        ...(tradeInOffset.trim() ? { trade_in_offset: tradeInOffset.trim() } : {}),
      }),
    onSuccess: setPreview,
    onError: (err) => toast.error(errorMessage(err, "Unable to calculate payout.")),
  });

  const barcodeMut = useMutation({
    mutationFn: () => dealerApi.parseBarcode(barcodeRaw.trim()),
    onSuccess: (meta) => {
      if (meta.full_name) setSellerName(meta.full_name);
      if (meta.dl_number_last4) setDlLast4(meta.dl_number_last4);
      toast.success("Driver's license barcode parsed.");
      setBarcodeRaw("");
    },
    onError: (err) => toast.error(errorMessage(err, "Could not parse barcode.")),
  });

  const releaseHoldMut = useMutation({
    mutationFn: () => dealerApi.releaseHold(holdTarget!.itemId, holdReason.trim()),
    onSuccess: () => {
      toast.success("Police hold released.");
      setHoldTarget(null);
      setHoldReason("");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to release hold.")),
  });

  const commitMut = useMutation({
    mutationFn: () =>
      dealerApi.createBuyTicket({
        lines: lines.map(toLineInput),
        customer: { name: sellerName.trim(), phone: sellerPhone.trim(), customer_type: "SELLER" },
        hold_days: holdDays.trim() === "" ? null : Number(holdDays),
        ...(tradeInOffset.trim() ? { trade_in_offset: tradeInOffset.trim() } : {}),
        ...(paymentMethod ? { payment_method: paymentMethod } : {}),
        ...(dlLast4.trim() ? { dl_number_last4: dlLast4.trim() } : {}),
        ...(ticketNotes.trim() ? { notes: ticketNotes.trim() } : {}),
      }),
    onSuccess: (ticket) => {
      toast.success(`Buy ticket saved: ${formatMoney(ticket.total_payout)} paid out.`);
      notifyWantListMatches(toast, ticket.want_list_matches);
      setLines([{ kind: "SCRAP_GOLD", values: {} }]);
      setPreview(null);
      setSellerName("");
      setSellerPhone("");
      setHoldDays("");
      setTradeInOffset("");
      setPaymentMethod("");
      setDlLast4("");
      setTicketNotes("");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
      void qc.invalidateQueries({ queryKey: ["items"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to save buy ticket.")),
  });

  function updateLine(index: number, patch: Partial<DraftLine>) {
    setLines((prev) => prev.map((l, i) => (i === index ? { ...l, ...patch } : l)));
  }

  function onCommit(e: FormEvent) {
    e.preventDefault();
    if (!sellerName.trim()) {
      toast.error("Seller name is required.");
      return;
    }
    commitMut.mutate();
  }

  return (
    <div className="space-y-4">
      <Section title="New buy ticket" subtitle="Live 5-metal spot calculator with police hold lock and ID capture.">
        <form onSubmit={onCommit} className="space-y-3">
          {lines.map((line, index) => (
            <div key={index} className="grid grid-cols-2 md:grid-cols-6 gap-2 items-end">
              <select
                aria-label={`Line ${index + 1} type`}
                className={FIELD}
                value={line.kind}
                onChange={(e) => updateLine(index, { kind: e.target.value as BuyLineKind, values: {} })}
              >
                {(Object.keys(KIND_LABELS) as BuyLineKind[]).map((k) => (
                  <option key={k} value={k}>
                    {KIND_LABELS[k]}
                  </option>
                ))}
              </select>
              {LINE_FIELDS[line.kind].map(([key, label]) => (
                <input
                  key={key}
                  aria-label={`Line ${index + 1} ${label}`}
                  placeholder={label}
                  className={FIELD}
                  value={line.values[key] ?? ""}
                  onChange={(e) => updateLine(index, { values: { ...line.values, [key]: e.target.value } })}
                />
              ))}
              <input
                aria-label={`Line ${index + 1} payout %`}
                placeholder="Payout % (optional)"
                className={FIELD}
                value={line.values.payout_pct ?? ""}
                onChange={(e) => updateLine(index, { values: { ...line.values, payout_pct: e.target.value } })}
              />
              <button
                type="button"
                className={BTN_SECONDARY}
                onClick={() => setLines((prev) => prev.filter((_, i) => i !== index))}
                disabled={lines.length === 1}
              >
                Remove line
              </button>
            </div>
          ))}
          <button
            type="button"
            className={BTN_SECONDARY}
            onClick={() => setLines((prev) => [...prev, { kind: "SCRAP_GOLD", values: {} }])}
          >
            Add line
          </button>

          <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
            <input
              aria-label="Seller name"
              placeholder="Seller name"
              className={FIELD}
              value={sellerName}
              onChange={(e) => setSellerName(e.target.value)}
            />
            <input
              aria-label="Seller phone"
              placeholder="Seller phone"
              className={FIELD}
              value={sellerPhone}
              onChange={(e) => setSellerPhone(e.target.value)}
            />
            <input
              aria-label="Police hold days"
              placeholder="Police hold days (default)"
              className={FIELD}
              value={holdDays}
              onChange={(e) => setHoldDays(e.target.value)}
            />
          </div>

          <div className="grid grid-cols-1 md:grid-cols-4 gap-2">
            <input
              aria-label="Trade-in offset"
              placeholder="Trade-in offset ($)"
              className={FIELD}
              value={tradeInOffset}
              onChange={(e) => setTradeInOffset(e.target.value)}
            />
            <select
              aria-label="Payment method"
              className={FIELD}
              value={paymentMethod}
              onChange={(e) => setPaymentMethod(e.target.value)}
            >
              <option value="">Payment method...</option>
              {PAYMENT_METHODS.map((pm) => (
                <option key={pm} value={pm}>
                  {pm.replace("_", " ")}
                </option>
              ))}
            </select>
            <input
              aria-label="DL last 4"
              placeholder="DL last 4"
              className={FIELD}
              maxLength={4}
              value={dlLast4}
              onChange={(e) => setDlLast4(e.target.value)}
            />
            <input
              aria-label="Ticket notes"
              placeholder="Notes (optional)"
              className={FIELD}
              value={ticketNotes}
              onChange={(e) => setTicketNotes(e.target.value)}
            />
          </div>

          <div className="flex flex-wrap gap-2 items-center">
            <input
              aria-label="Driver's license barcode"
              placeholder="Paste PDF417 DL barcode payload (optional)"
              className={`${FIELD} flex-1 min-w-[14rem]`}
              value={barcodeRaw}
              onChange={(e) => setBarcodeRaw(e.target.value)}
            />
            <button
              type="button"
              className={BTN_SECONDARY}
              disabled={!barcodeRaw.trim() || barcodeMut.isPending}
              onClick={() => barcodeMut.mutate()}
            >
              Parse barcode
            </button>
          </div>

          <div className="flex flex-wrap gap-2">
            <button type="button" className={BTN_SECONDARY} disabled={calcMut.isPending} onClick={() => calcMut.mutate()}>
              Calculate payout
            </button>
            <button type="submit" className={BTN} disabled={commitMut.isPending}>
              Commit ticket
            </button>
          </div>
        </form>

        {preview && (
          <div aria-label="Payout preview" className="rounded-xl bg-slate-950/70 border border-slate-800 p-3 text-xs space-y-1">
            {preview.lines.map((l, i) => (
              <div key={i} className="flex justify-between gap-3">
                <span>{l.description}</span>
                <span className="font-mono">{formatMoney(l.payout)}</span>
              </div>
            ))}
            <div className="flex justify-between border-t border-slate-800 pt-1 font-semibold text-slate-100">
              <span>Total payout</span>
              <span className="font-mono">{formatMoney(preview.total_payout)}</span>
            </div>
          </div>
        )}
      </Section>

      <Section title="Recent buy tickets">
        {(tickets.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-400">No buy tickets yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {(tickets.data ?? []).map((t) => (
              <li key={t.id} className="py-2 space-y-1">
                <div className="flex flex-wrap justify-between gap-2">
                  <span>
                    {t.customer_name || "Walk-in"} · {t.lines.length} line{t.lines.length === 1 ? "" : "s"}
                  </span>
                  <span className="font-mono">{formatMoney(t.total_payout)}</span>
                  <span className="text-slate-400">
                    {t.hold_until ? `Hold until ${new Date(t.hold_until).toLocaleDateString()}` : "No hold"}
                    {t.compliance_complete ? "" : " · ID incomplete"}
                  </span>
                </div>
                {t.hold_until &&
                  t.lines.some((ln) => ln.item_id) && (
                    <div className="flex flex-wrap gap-2">
                      {t.lines
                        .filter((ln) => ln.item_id)
                        .map((ln) => (
                          <button
                            key={ln.id}
                            type="button"
                            className="inline-flex items-center gap-1 text-[11px] text-amber-300 hover:underline"
                            onClick={() => setHoldTarget({ itemId: ln.item_id!, label: ln.description })}
                          >
                            <ShieldCheck className="h-3 w-3" /> Release hold ({ln.description})
                          </button>
                        ))}
                    </div>
                  )}
              </li>
            ))}
          </ul>
        )}
      </Section>

      {holdTarget && (
        <Modal title="Release Police Hold" onClose={() => setHoldTarget(null)}>
          <p className="text-xs text-slate-300">
            Releasing the hold on <span className="font-semibold">{holdTarget.label}</span> early requires an audit
            reason (owner only).
          </p>
          <input
            aria-label="Hold release reason"
            placeholder="Audit reason"
            className={FIELD}
            value={holdReason}
            onChange={(e) => setHoldReason(e.target.value)}
          />
          <div className="flex justify-end gap-2">
            <button type="button" className={BTN_SECONDARY} onClick={() => setHoldTarget(null)}>
              Cancel
            </button>
            <button
              type="button"
              className={BTN}
              disabled={!holdReason.trim() || releaseHoldMut.isPending}
              onClick={() => releaseHoldMut.mutate()}
            >
              Confirm release
            </button>
          </div>
        </Modal>
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Consignments
// ---------------------------------------------------------------------------

function ConsignmentRow({ row }: { row: Consignment }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [price, setPrice] = useState("");
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["dealer"] });
    void qc.invalidateQueries({ queryKey: ["items"] });
  };
  const sellMut = useMutation({
    mutationFn: () => dealerApi.sellConsignment(row.id, { sale_price: price }),
    onSuccess: (c) => {
      toast.success(`Sold. Net due consignor: ${formatMoney(c.net_due_consignor)}.`);
      setPrice("");
      refresh();
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to record sale.")),
  });
  const returnMut = useMutation({
    mutationFn: () => dealerApi.returnConsignment(row.id),
    onSuccess: () => {
      toast.info("Returned to consignor.");
      refresh();
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to return consignment.")),
  });
  const settleMut = useMutation({
    mutationFn: () => dealerApi.settleConsignments({ consignment_ids: [row.id] }),
    onSuccess: () => {
      toast.success("Consignor settled.");
      refresh();
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to settle.")),
  });
  const statementMut = useMutation({
    mutationFn: (format: "csv" | "pdf") =>
      dealerApi.consignorStatement({ customer_id: row.customer_id, format }).then((blob) => ({ blob, format })),
    onSuccess: ({ blob, format }) => saveBlob(`consignor-statement.${format}`, blob),
    onError: (err) => toast.error(errorMessage(err, "Unable to build statement.")),
  });

  const badge = CONSIGNMENT_STATUS_BADGE[row.status] ?? "bg-slate-800 text-slate-300 border-slate-700";

  return (
    <li className="py-2.5 space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="font-medium text-slate-100">{row.item_title}</span>
          <span className={`px-2 py-0.5 rounded-full text-[11px] font-medium border ${badge}`}>
            {row.status.replace("_", " ")}
          </span>
        </div>
        <span className="text-slate-400">
          {row.customer_name}
          {row.commission_pct ? ` · ${row.commission_pct}% comm` : ""}
          {row.flat_fee ? ` · ${formatMoney(row.flat_fee)} flat` : ""}
          {row.reserve_price ? ` · reserve ${formatMoney(row.reserve_price)}` : ""}
        </span>
        {row.net_due_consignor && (
          <span className="font-mono text-emerald-300">Due {formatMoney(row.net_due_consignor)}</span>
        )}
      </div>
      <div className="flex flex-wrap items-center gap-2">
        {row.status === "ACTIVE" && (
          <>
            <input
              aria-label={`Sale price for ${row.item_title}`}
              placeholder="Sale price"
              className={`${FIELD} !w-32`}
              value={price}
              onChange={(e) => setPrice(e.target.value)}
            />
            <button type="button" className={BTN} disabled={!price || sellMut.isPending} onClick={() => sellMut.mutate()}>
              Record sale
            </button>
            <button type="button" className={BTN_SECONDARY} onClick={() => returnMut.mutate()}>
              Return to consignor
            </button>
          </>
        )}
        {row.status === "PENDING_SETTLEMENT" && (
          <button type="button" className={BTN} onClick={() => settleMut.mutate()}>
            Settle payout
          </button>
        )}
        <button type="button" className={BTN_SECONDARY} onClick={() => statementMut.mutate("csv")}>
          Statement CSV
        </button>
        <button type="button" className={BTN_SECONDARY} onClick={() => statementMut.mutate("pdf")}>
          Statement PDF
        </button>
      </div>
    </li>
  );
}

function ConsignmentsTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const [customerId, setCustomerId] = useState("");
  const [itemId, setItemId] = useState("");
  const [commission, setCommission] = useState("");
  const [flatFee, setFlatFee] = useState("");
  const [reserve, setReserve] = useState("");
  const [notes, setNotes] = useState("");
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [quickAdd, setQuickAdd] = useState(false);
  const [settleMethod, setSettleMethod] = useState("");
  const [settleRef, setSettleRef] = useState("");
  const list = useQuery({ queryKey: ["dealer", "consignments"], queryFn: () => dealerApi.listConsignments() });

  const rows = list.data ?? [];
  const pendingRows = rows.filter((r) => r.status === "PENDING_SETTLEMENT");
  const visibleRows = statusFilter === "ALL" ? rows : rows.filter((r) => r.status === statusFilter);

  const createMut = useMutation({
    mutationFn: () =>
      dealerApi.createConsignment({
        customer_id: customerId,
        item_id: itemId,
        commission_pct: commission || undefined,
        ...(flatFee.trim() ? { flat_fee: flatFee.trim() } : {}),
        reserve_price: reserve || undefined,
        ...(notes.trim() ? { notes: notes.trim() } : {}),
      }),
    onSuccess: () => {
      toast.success("Consignment agreement created.");
      setItemId("");
      setCommission("");
      setFlatFee("");
      setReserve("");
      setNotes("");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to create consignment.")),
  });

  const batchSettleMut = useMutation({
    mutationFn: () =>
      dealerApi.settleConsignments({
        consignment_ids: pendingRows.map((r) => r.id),
        ...(settleMethod ? { payment_method: settleMethod } : {}),
        ...(settleRef.trim() ? { reference: settleRef.trim() } : {}),
      }),
    onSuccess: () => {
      toast.success(`Settled ${pendingRows.length} consignment(s).`);
      setSettleMethod("");
      setSettleRef("");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Batch settlement failed.")),
  });

  return (
    <div className="space-y-4">
      <Section title="Take in a consignment" subtitle="Add an existing consignor or create a new one inline.">
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <div className="md:col-span-2 flex gap-1.5">
            <CustomerSelect value={customerId} onChange={setCustomerId} label="Consignor" />
            <button
              type="button"
              onClick={() => setQuickAdd(true)}
              className="shrink-0 inline-flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-800 px-2.5 text-xs text-amber-200 hover:bg-slate-700"
            >
              <Plus className="h-3.5 w-3.5" /> New consignor
            </button>
          </div>
          <ItemSelect value={itemId} onChange={setItemId} />
          <input
            aria-label="Commission %"
            placeholder="Commission %"
            className={FIELD}
            value={commission}
            onChange={(e) => setCommission(e.target.value)}
          />
          <input
            aria-label="Flat fee"
            placeholder="Flat fee ($)"
            className={FIELD}
            value={flatFee}
            onChange={(e) => setFlatFee(e.target.value)}
          />
          <input
            aria-label="Reserve price"
            placeholder="Reserve price"
            className={FIELD}
            value={reserve}
            onChange={(e) => setReserve(e.target.value)}
          />
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            aria-label="Consignment notes"
            placeholder="Agreement notes (optional)"
            className={`${FIELD} flex-1 min-w-[12rem]`}
            value={notes}
            onChange={(e) => setNotes(e.target.value)}
          />
          <button
            type="button"
            className={BTN}
            disabled={!customerId || !itemId || createMut.isPending}
            onClick={() => createMut.mutate()}
          >
            Create consignment
          </button>
        </div>
      </Section>

      {pendingRows.length > 0 && (
        <Section title={`Batch settle ${pendingRows.length} pending payout${pendingRows.length === 1 ? "" : "s"}`}>
          <div className="flex flex-wrap gap-2">
            <select
              aria-label="Settlement method"
              className={`${FIELD} !w-44`}
              value={settleMethod}
              onChange={(e) => setSettleMethod(e.target.value)}
            >
              <option value="">Method (optional)...</option>
              {PAYMENT_METHODS.map((pm) => (
                <option key={pm} value={pm}>
                  {pm.replace("_", " ")}
                </option>
              ))}
            </select>
            <input
              aria-label="Settlement reference"
              placeholder="Check / ref # (optional)"
              className={`${FIELD} !w-48`}
              value={settleRef}
              onChange={(e) => setSettleRef(e.target.value)}
            />
            <button
              type="button"
              className={BTN}
              disabled={batchSettleMut.isPending}
              onClick={() => batchSettleMut.mutate()}
            >
              Settle all pending
            </button>
          </div>
        </Section>
      )}

      <Section title="Consignment ledger">
        <div className="flex flex-wrap gap-1.5">
          {[
            ["ALL", "All"],
            ["ACTIVE", "Active"],
            ["PENDING_SETTLEMENT", "Pending Settlement"],
            ["SETTLED", "Settled"],
            ["RETURNED", "Returned"],
          ].map(([key, label]) => {
            const count = key === "ALL" ? rows.length : rows.filter((r) => r.status === key).length;
            return (
              <button
                key={key}
                type="button"
                onClick={() => setStatusFilter(key)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                  statusFilter === key
                    ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                    : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
                }`}
              >
                {label} ({count})
              </button>
            );
          })}
        </div>
        {visibleRows.length === 0 ? (
          <p className="text-xs text-slate-400">No consignments yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {visibleRows.map((row) => (
              <ConsignmentRow key={row.id} row={row} />
            ))}
          </ul>
        )}
      </Section>

      {quickAdd && (
        <QuickAddCustomerModal
          title="New consignor"
          defaultType="CONSIGNOR"
          onCreated={(c) => setCustomerId(c.id)}
          onClose={() => setQuickAdd(false)}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Memos
// ---------------------------------------------------------------------------

function MemosTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const [customerId, setCustomerId] = useState("");
  const [itemId, setItemId] = useState("");
  const [dueDate, setDueDate] = useState("");
  const [memoPrice, setMemoPrice] = useState("");
  const [invoicePrices, setInvoicePrices] = useState<Record<string, string>>({});
  const [statusFilter, setStatusFilter] = useState<string>("ALL");
  const [quickAdd, setQuickAdd] = useState(false);
  const list = useQuery({ queryKey: ["dealer", "memos"], queryFn: () => dealerApi.listMemos() });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["dealer"] });
    void qc.invalidateQueries({ queryKey: ["items"] });
  };

  const rows = list.data ?? [];
  const visibleRows =
    statusFilter === "ALL"
      ? rows
      : statusFilter === "OVERDUE"
        ? rows.filter((m) => m.status === "OUT" && m.is_overdue)
        : rows.filter((m) => m.status === statusFilter);

  const createMut = useMutation({
    mutationFn: () =>
      dealerApi.createMemo({
        customer_id: customerId,
        item_id: itemId,
        due_date: dueDate,
        memo_price: memoPrice || undefined,
      }),
    onSuccess: () => {
      toast.success("Item sent out on memo.");
      setItemId("");
      setMemoPrice("");
      refresh();
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to create memo.")),
  });
  const actionMut = useMutation({
    mutationFn: (args: { id: string; action: "sight" | "return" | "invoice" }) => {
      if (args.action === "sight") return dealerApi.markMemoSightSeen(args.id);
      if (args.action === "return") return dealerApi.returnMemo(args.id);
      return dealerApi.invoiceMemo(args.id, { sold_price: invoicePrices[args.id] ?? "" });
    },
    onSuccess: (_memo, args) => {
      toast.success(
        args.action === "sight" ? "Marked sight-seen." : args.action === "return" ? "Memo returned." : "Memo invoiced.",
      );
      refresh();
    },
    onError: (err) => toast.error(errorMessage(err, "Memo action failed.")),
  });

  return (
    <div className="space-y-4">
      <Section title="Send an item out on memo">
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <div className="md:col-span-2 flex gap-1.5">
            <CustomerSelect value={customerId} onChange={setCustomerId} label="Memo dealer" />
            <button
              type="button"
              onClick={() => setQuickAdd(true)}
              className="shrink-0 inline-flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-800 px-2.5 text-xs text-amber-200 hover:bg-slate-700"
            >
              <Plus className="h-3.5 w-3.5" /> New dealer
            </button>
          </div>
          <ItemSelect value={itemId} onChange={setItemId} />
          <input
            aria-label="Memo due date"
            type="date"
            className={FIELD}
            value={dueDate}
            onChange={(e) => setDueDate(e.target.value)}
          />
          <input
            aria-label="Memo price"
            placeholder="Memo price"
            className={FIELD}
            value={memoPrice}
            onChange={(e) => setMemoPrice(e.target.value)}
          />
          <button
            type="button"
            className={BTN}
            disabled={!customerId || !itemId || !dueDate || createMut.isPending}
            onClick={() => createMut.mutate()}
          >
            Send on memo
          </button>
        </div>
      </Section>
      <Section title="Memo ledger">
        <div className="flex flex-wrap gap-1.5">
          {[
            ["ALL", "All"],
            ["OUT", "Out"],
            ["OVERDUE", "Overdue"],
            ["RETURNED", "Returned"],
            ["INVOICED", "Invoiced"],
          ].map(([key, label]) => (
            <button
              key={key}
              type="button"
              onClick={() => setStatusFilter(key)}
              className={`px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                statusFilter === key
                  ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                  : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
              }`}
            >
              {label}
            </button>
          ))}
        </div>
        {visibleRows.length === 0 ? (
          <p className="text-xs text-slate-400">No memos yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {visibleRows.map((m) => (
              <li key={m.id} className="py-2 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-slate-100">{m.item_title}</span>
                  <span className="text-slate-400">
                    {m.customer_name} · due {m.due_date} · {m.status}
                    {m.memo_price ? ` · ${formatMoney(m.memo_price)}` : ""}
                  </span>
                  {m.status === "OUT" && m.is_overdue && (
                    <span className="px-2 py-0.5 rounded-full bg-rose-500/15 text-rose-300 border border-rose-500/30">
                      {m.days_overdue}d overdue
                    </span>
                  )}
                </div>
                {m.status === "OUT" && (
                  <div className="flex flex-wrap items-center gap-2">
                    <button
                      type="button"
                      className={BTN_SECONDARY}
                      disabled={m.sight_seen}
                      onClick={() => actionMut.mutate({ id: m.id, action: "sight" })}
                    >
                      {m.sight_seen ? "Sight seen" : "Mark sight-seen"}
                    </button>
                    <button
                      type="button"
                      className={BTN_SECONDARY}
                      onClick={() => actionMut.mutate({ id: m.id, action: "return" })}
                    >
                      Mark returned
                    </button>
                    <input
                      aria-label={`Invoice price for ${m.item_title}`}
                      placeholder="Invoice price"
                      className={`${FIELD} !w-32`}
                      value={invoicePrices[m.id] ?? ""}
                      onChange={(e) => setInvoicePrices((prev) => ({ ...prev, [m.id]: e.target.value }))}
                    />
                    <button
                      type="button"
                      className={BTN}
                      disabled={!invoicePrices[m.id]}
                      onClick={() => actionMut.mutate({ id: m.id, action: "invoice" })}
                    >
                      Invoice
                    </button>
                  </div>
                )}
              </li>
            ))}
          </ul>
        )}
      </Section>
      {quickAdd && (
        <QuickAddCustomerModal
          title="New wholesale dealer"
          defaultType="WHOLESALE"
          onCreated={(c) => setCustomerId(c.id)}
          onClose={() => setQuickAdd(false)}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Customers (CRM)
// ---------------------------------------------------------------------------

function CustomerDetailModal({ customerId, onClose }: { customerId: string; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [stateCode, setStateCode] = useState("");
  const [certNumber, setCertNumber] = useState("");
  const [expiresAt, setExpiresAt] = useState("");
  const detail = useQuery({
    queryKey: ["dealer", "customer-detail", customerId],
    queryFn: () => dealerApi.getCustomer(customerId),
  });

  const addCertMut = useMutation({
    mutationFn: () =>
      dealerApi.createCertificate(customerId, {
        state_code: stateCode.trim().toUpperCase(),
        cert_number: certNumber.trim(),
        expires_at: expiresAt || null,
      }),
    onSuccess: () => {
      toast.success("Resale certificate added.");
      setStateCode("");
      setCertNumber("");
      setExpiresAt("");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to add certificate.")),
  });

  const delCertMut = useMutation({
    mutationFn: (certId: string) => dealerApi.deleteCertificate(certId),
    onSuccess: () => {
      toast.info("Certificate removed.");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to remove certificate.")),
  });

  return (
    <Modal title={detail.data?.name ?? "Customer details"} onClose={onClose}>
      {detail.isLoading ? (
        <p className="text-xs text-slate-400">Loading profile…</p>
      ) : !detail.data ? (
        <p className="text-xs text-rose-300">Could not load customer profile.</p>
      ) : (
        <div className="space-y-4 text-xs">
          <p className="text-slate-400">
            {detail.data.customer_type} · {detail.data.phone || "No phone"} · {detail.data.email || "No email"} ·{" "}
            {detail.data.want_list_count} active want{detail.data.want_list_count === 1 ? "" : "s"}
          </p>
          <div className="space-y-2">
            <h4 className="font-semibold text-slate-200">Resale Tax-Exempt Certificates</h4>
            <div className="grid grid-cols-4 gap-2">
              <input
                aria-label="Cert state"
                placeholder="ST"
                maxLength={2}
                className={FIELD}
                value={stateCode}
                onChange={(e) => setStateCode(e.target.value)}
              />
              <input
                aria-label="Cert number"
                placeholder="Cert #"
                className={`${FIELD} col-span-2`}
                value={certNumber}
                onChange={(e) => setCertNumber(e.target.value)}
              />
              <input
                aria-label="Cert expires"
                type="date"
                className={FIELD}
                value={expiresAt}
                onChange={(e) => setExpiresAt(e.target.value)}
              />
            </div>
            <button
              type="button"
              className={BTN}
              disabled={!stateCode.trim() || !certNumber.trim() || addCertMut.isPending}
              onClick={() => addCertMut.mutate()}
            >
              Add certificate
            </button>
            {detail.data.certificates.length === 0 ? (
              <p className="text-slate-500">No resale certificates on file.</p>
            ) : (
              <ul className="divide-y divide-slate-800">
                {detail.data.certificates.map((cert) => (
                  <li key={cert.id} className="py-1.5 flex items-center justify-between gap-2">
                    <span>
                      {cert.state_code} #{cert.cert_number}
                      {cert.expires_at ? ` · exp ${cert.expires_at}` : ""}
                    </span>
                    <button
                      type="button"
                      aria-label={`Delete certificate ${cert.cert_number}`}
                      className={BTN_SECONDARY}
                      onClick={() => delCertMut.mutate(cert.id)}
                    >
                      Delete
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </div>
          <div className="space-y-1.5">
            <h4 className="font-semibold text-slate-200">Transaction History</h4>
            {detail.data.history.length === 0 ? (
              <p className="text-slate-500">No transactions yet.</p>
            ) : (
              <ul className="divide-y divide-slate-800">
                {detail.data.history.map((h) => (
                  <li key={h.id} className="py-1.5 flex justify-between gap-2">
                    <span>
                      {h.kind}: {h.label} ({h.status})
                    </span>
                    <span className="font-mono text-slate-300">{formatMoney(h.amount)}</span>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>
      )}
    </Modal>
  );
}

function CustomersTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [type, setType] = useState("BUYER");
  const [notes, setNotes] = useState("");
  const [search, setSearch] = useState("");
  const [typeFilter, setTypeFilter] = useState<string>("ALL");
  const [editing, setEditing] = useState<DealerCustomer | null>(null);
  const [detailId, setDetailId] = useState<string | null>(null);
  const list = useCustomers();

  const needle = search.trim().toLowerCase();
  const rows = (list.data ?? []).filter(
    (c) =>
      (typeFilter === "ALL" || c.customer_type === typeFilter) &&
      (!needle || `${c.name} ${c.email} ${c.phone}`.toLowerCase().includes(needle)),
  );

  const createMut = useMutation({
    mutationFn: () =>
      dealerApi.createCustomer({
        name: name.trim(),
        phone,
        email,
        customer_type: type,
        ...(notes.trim() ? { notes: notes.trim() } : {}),
      }),
    onSuccess: (c) => {
      toast.success(`Added ${c.name}.`);
      setName("");
      setPhone("");
      setEmail("");
      setNotes("");
      void qc.invalidateQueries({ queryKey: ["dealer", "customers"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to add customer.")),
  });
  const updateMut = useMutation({
    mutationFn: (c: DealerCustomer) =>
      dealerApi.updateCustomer(c.id, {
        name: c.name.trim(),
        phone: c.phone,
        email: c.email,
        customer_type: c.customer_type,
        notes: c.notes,
      }),
    onSuccess: () => {
      toast.success("Customer updated.");
      setEditing(null);
      void qc.invalidateQueries({ queryKey: ["dealer", "customers"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to update customer.")),
  });
  const deleteMut = useMutation({
    mutationFn: (c: DealerCustomer) => dealerApi.deleteCustomer(c.id),
    onSuccess: () => {
      toast.info("Customer removed.");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to remove customer.")),
  });

  return (
    <div className="space-y-4">
      <Section title="Add customer">
        <div className="grid grid-cols-1 md:grid-cols-6 gap-2">
          <input aria-label="Customer name" placeholder="Name" className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
          <input aria-label="Customer phone" placeholder="Phone" className={FIELD} value={phone} onChange={(e) => setPhone(e.target.value)} />
          <input aria-label="Customer email" placeholder="Email" className={FIELD} value={email} onChange={(e) => setEmail(e.target.value)} />
          <select aria-label="Customer type" className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
            {CUSTOMER_TYPES.map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <input aria-label="Customer notes" placeholder="Notes (optional)" className={FIELD} value={notes} onChange={(e) => setNotes(e.target.value)} />
          <button type="button" className={BTN} disabled={!name.trim() || createMut.isPending} onClick={() => createMut.mutate()}>
            Add customer
          </button>
        </div>
      </Section>
      <Section title="Customers">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex flex-wrap gap-1.5">
            {["ALL", ...CUSTOMER_TYPES].map((t) => (
              <button
                key={t}
                type="button"
                onClick={() => setTypeFilter(t)}
                className={`px-2.5 py-1 rounded-full text-[11px] font-medium border ${
                  typeFilter === t
                    ? "bg-amber-500/20 text-amber-200 border-amber-500/40"
                    : "bg-slate-950 text-slate-400 border-slate-800 hover:text-slate-200"
                }`}
              >
                {t}
              </button>
            ))}
          </div>
          <div className="relative w-full sm:w-56">
            <Search className="h-3.5 w-3.5 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" />
            <input
              type="search"
              aria-label="Search customers"
              placeholder="Search customers…"
              className={`${FIELD} pl-8 !py-1.5 !text-xs`}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
          </div>
        </div>
        {rows.length === 0 ? (
          <p className="text-xs text-slate-400">No customers yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {rows.map((c) => (
              <li key={c.id} className="py-2 flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-slate-100">{c.name}</span>
                <span className="text-slate-400">
                  {c.customer_type} · {c.certificate_count} resale cert{c.certificate_count === 1 ? "" : "s"}
                </span>
                {c.exempt_alert && (
                  <span className="px-2 py-0.5 rounded-full bg-amber-500/15 text-amber-300 border border-amber-500/30">
                    {c.exempt_alert === "EXEMPT_CERT_EXPIRED" ? "Certificate expired" : "Certificate expiring"}
                  </span>
                )}
                <div className="flex items-center gap-1.5">
                  <button type="button" className={BTN_SECONDARY} onClick={() => setDetailId(c.id)}>
                    Certs &amp; History
                  </button>
                  <button type="button" className={BTN_SECONDARY} onClick={() => setEditing(c)}>
                    Edit
                  </button>
                  <button type="button" className={BTN_SECONDARY} onClick={() => deleteMut.mutate(c)}>
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {editing && (
        <Modal title={`Edit ${editing.name}`} onClose={() => setEditing(null)}>
          <div className="space-y-3">
            <input
              aria-label="Edit customer name"
              className={FIELD}
              value={editing.name}
              onChange={(e) => setEditing({ ...editing, name: e.target.value })}
            />
            <div className="grid grid-cols-2 gap-2">
              <input
                aria-label="Edit customer phone"
                className={FIELD}
                value={editing.phone}
                onChange={(e) => setEditing({ ...editing, phone: e.target.value })}
              />
              <input
                aria-label="Edit customer email"
                className={FIELD}
                value={editing.email}
                onChange={(e) => setEditing({ ...editing, email: e.target.value })}
              />
            </div>
            <select
              aria-label="Edit customer type"
              className={FIELD}
              value={editing.customer_type}
              onChange={(e) => setEditing({ ...editing, customer_type: e.target.value })}
            >
              {CUSTOMER_TYPES.map((t) => (
                <option key={t} value={t}>
                  {t}
                </option>
              ))}
            </select>
            <input
              aria-label="Edit customer notes"
              placeholder="Notes"
              className={FIELD}
              value={editing.notes}
              onChange={(e) => setEditing({ ...editing, notes: e.target.value })}
            />
            <div className="flex justify-end gap-2">
              <button type="button" className={BTN_SECONDARY} onClick={() => setEditing(null)}>
                Cancel
              </button>
              <button
                type="button"
                className={BTN}
                disabled={!editing.name.trim() || updateMut.isPending}
                onClick={() => updateMut.mutate(editing)}
              >
                Save customer
              </button>
            </div>
          </div>
        </Modal>
      )}

      {detailId && <CustomerDetailModal customerId={detailId} onClose={() => setDetailId(null)} />}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Want lists
// ---------------------------------------------------------------------------

function WantsTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const [customerId, setCustomerId] = useState("");
  const [series, setSeries] = useState("");
  const [yearMin, setYearMin] = useState("");
  const [yearMax, setYearMax] = useState("");
  const [gradeMin, setGradeMin] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [notes, setNotes] = useState("");
  const [quickAdd, setQuickAdd] = useState(false);
  const [matches, setMatches] = useState<WantListMatch[]>([]);
  const list = useQuery({ queryKey: ["dealer", "wants"], queryFn: () => dealerApi.listWantLists() });

  const createMut = useMutation({
    mutationFn: () => {
      const criteria: Record<string, unknown> = {};
      if (series.trim()) criteria.series = series.trim();
      if (yearMin) criteria.year_min = Number(yearMin);
      if (yearMax) criteria.year_max = Number(yearMax);
      if (gradeMin) criteria.grade_min = Number(gradeMin);
      return dealerApi.createWantList({
        customer_id: customerId,
        criteria,
        max_price: maxPrice || undefined,
        ...(notes.trim() ? { notes: notes.trim() } : {}),
      });
    },
    onSuccess: () => {
      toast.success("Want list saved. New intake will be matched automatically.");
      setSeries("");
      setYearMin("");
      setYearMax("");
      setGradeMin("");
      setMaxPrice("");
      setNotes("");
      void qc.invalidateQueries({ queryKey: ["dealer", "wants"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to save want list.")),
  });
  const toggleMut = useMutation({
    mutationFn: ({ id, is_active }: { id: string; is_active: boolean }) =>
      dealerApi.updateWantList(id, { is_active }),
    onSuccess: () => {
      toast.success("Want list updated.");
      void qc.invalidateQueries({ queryKey: ["dealer", "wants"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to update want list.")),
  });
  const reserveMut = useMutation({
    mutationFn: (m: WantListMatch) => dealerApi.reserveWantList(m.want_list_id, m.item_id),
    onSuccess: (_w, m) => {
      toast.success(`Reserved "${m.item_title}" for ${m.customer_name}.`);
      setMatches((prev) => prev.filter((x) => !(x.want_list_id === m.want_list_id && x.item_id === m.item_id)));
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to reserve item.")),
  });
  const deleteMut = useMutation({
    mutationFn: (id: string) => dealerApi.deleteWantList(id),
    onSuccess: () => {
      toast.info("Want list removed.");
      void qc.invalidateQueries({ queryKey: ["dealer", "wants"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to remove want list.")),
  });
  const scanMut = useMutation({
    mutationFn: () => dealerApi.scanWantListMatches(),
    onSuccess: (found) => {
      setMatches(found);
      if (notifyWantListMatches(toast, found) === 0) toast.info("No vault items match your customers' want lists.");
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to scan for matches.")),
  });

  return (
    <div className="space-y-4">
      <Section title="Add a customer want">
        <div className="grid grid-cols-2 md:grid-cols-7 gap-2">
          <div className="col-span-2 flex gap-1.5">
            <CustomerSelect value={customerId} onChange={setCustomerId} />
            <button
              type="button"
              onClick={() => setQuickAdd(true)}
              className="shrink-0 inline-flex items-center gap-1 rounded-xl border border-slate-700 bg-slate-800 px-2.5 text-xs text-amber-200 hover:bg-slate-700"
            >
              <Plus className="h-3.5 w-3.5" /> New customer
            </button>
          </div>
          <input aria-label="Want series" placeholder="Series (e.g. Morgan)" className={FIELD} value={series} onChange={(e) => setSeries(e.target.value)} />
          <input aria-label="Want year from" placeholder="Year from" className={FIELD} value={yearMin} onChange={(e) => setYearMin(e.target.value)} />
          <input aria-label="Want year to" placeholder="Year to" className={FIELD} value={yearMax} onChange={(e) => setYearMax(e.target.value)} />
          <input aria-label="Want minimum grade" placeholder="Min grade (e.g. 63)" className={FIELD} value={gradeMin} onChange={(e) => setGradeMin(e.target.value)} />
          <input aria-label="Want max price" placeholder="Max price" className={FIELD} value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} />
        </div>
        <div className="flex flex-wrap gap-2">
          <input aria-label="Want notes" placeholder="Notes (optional)" className={`${FIELD} flex-1 min-w-[12rem]`} value={notes} onChange={(e) => setNotes(e.target.value)} />
          <button type="button" className={BTN} disabled={!customerId || createMut.isPending} onClick={() => createMut.mutate()}>
            Save want
          </button>
        </div>
      </Section>

      {matches.length > 0 && (
        <Section title="Matched Inventory">
          <ul className="divide-y divide-slate-800 text-xs">
            {matches.map((m) => (
              <li key={`${m.want_list_id}-${m.item_id}`} className="py-2 flex flex-wrap items-center justify-between gap-2">
                <span>
                  <span className="font-medium text-slate-100">{m.item_title}</span> → {m.customer_name}
                </span>
                <button
                  type="button"
                  className={BTN}
                  disabled={reserveMut.isPending}
                  onClick={() => reserveMut.mutate(m)}
                >
                  Reserve item
                </button>
              </li>
            ))}
          </ul>
        </Section>
      )}

      <Section title="Customer want lists">
        <button type="button" className={BTN_SECONDARY} onClick={() => scanMut.mutate()}>
          Scan vault for matches
        </button>
        {(list.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-400">No want lists yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {(list.data ?? []).map((w) => (
              <li key={w.id} className="py-2 flex flex-wrap items-center justify-between gap-2">
                <span className="font-medium text-slate-100">{w.customer_name}</span>
                <span className="text-slate-400">
                  {Object.entries(w.criteria)
                    .map(([k, v]) => `${k}: ${String(v)}`)
                    .join(", ")}
                  {w.max_price ? ` · up to ${formatMoney(w.max_price)}` : ""}
                </span>
                <div className="flex items-center gap-1.5">
                  <button
                    type="button"
                    className={BTN_SECONDARY}
                    onClick={() => toggleMut.mutate({ id: w.id, is_active: !w.is_active })}
                  >
                    {w.is_active ? "Pause" : "Resume"}
                  </button>
                  <button type="button" className={BTN_SECONDARY} onClick={() => deleteMut.mutate(w.id)}>
                    Remove
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </Section>

      {quickAdd && (
        <QuickAddCustomerModal
          title="New customer"
          defaultType="BUYER"
          onCreated={(c) => setCustomerId(c.id)}
          onClose={() => setQuickAdd(false)}
        />
      )}
    </div>
  );
}

// ---------------------------------------------------------------------------
// Dealer Settings
// ---------------------------------------------------------------------------

function DealerSettingsTab({ settings }: { settings: DealerSettings }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [payouts, setPayouts] = useState<Record<string, string>>(() => ({
    ...settings.default_payout_pcts,
    ...settings.payout_pcts,
  }));
  const [holdDays, setHoldDays] = useState(String(settings.default_hold_days));
  const [retentionDays, setRetentionDays] = useState(String(settings.id_retention_days));

  const saveMut = useMutation({
    mutationFn: () =>
      dealerApi.updateSettings({
        payout_pcts: payouts,
        default_hold_days: Number(holdDays),
        id_retention_days: Number(retentionDays),
      }),
    onSuccess: () => {
      toast.success("Dealer settings saved.");
      void qc.invalidateQueries({ queryKey: ["dealer", "settings"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to save settings.")),
  });

  const keys = Object.keys(payouts);

  return (
    <Section
      title="Buy Desk Defaults & Compliance"
      subtitle="Configure default payout percentages, police hold periods, and seller ID retention (owner only)."
    >
      <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
        <div>
          <label className="block text-xs text-slate-400 mb-1" htmlFor="dealer-hold-days">
            Default police hold days
          </label>
          <input
            id="dealer-hold-days"
            type="number"
            min={0}
            max={365}
            className={FIELD}
            value={holdDays}
            onChange={(e) => setHoldDays(e.target.value)}
          />
        </div>
        <div>
          <label className="block text-xs text-slate-400 mb-1" htmlFor="dealer-id-retention">
            Seller ID retention days
          </label>
          <input
            id="dealer-id-retention"
            type="number"
            min={0}
            max={3650}
            className={FIELD}
            value={retentionDays}
            onChange={(e) => setRetentionDays(e.target.value)}
          />
        </div>
      </div>

      {keys.length > 0 && (
        <div className="grid grid-cols-2 md:grid-cols-4 gap-2 pt-2">
          {keys.map((key) => (
            <div key={key}>
              <label className="block text-[11px] uppercase text-slate-400 mb-1" htmlFor={`payout-${key}`}>
                {key.replace(/_/g, " ")} %
              </label>
              <input
                id={`payout-${key}`}
                className={FIELD}
                value={payouts[key]}
                onChange={(e) => setPayouts((prev) => ({ ...prev, [key]: e.target.value }))}
              />
            </div>
          ))}
        </div>
      )}

      <div className="pt-2">
        <button type="button" className={BTN} disabled={saveMut.isPending} onClick={() => saveMut.mutate()}>
          Save dealer settings
        </button>
      </div>
    </Section>
  );
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export function DealerDeskPage({ plan }: { plan?: PlanSummary | null }) {
  const [tab, setTab] = useState<TabKey>("buy");
  const probe = useQuery({
    queryKey: ["dealer", "settings"],
    queryFn: () => dealerApi.getSettings(),
    enabled: plan?.dealer_suite !== false,
    retry: false,
  });
  const gated = plan?.dealer_suite === false ? "DEALER_PRO" : gateFrom(probe.error);

  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold tracking-tight flex items-center gap-2">
          <Briefcase className="h-6 w-6 text-violet-400" /> Dealer Desk
        </h1>
        <p className="text-sm text-slate-400">
          Buy from walk-ins at live spot, track consignments and memos, and match new stock to customer want lists.
        </p>
      </div>
      {gated ? (
        <UpgradeNotice requiredTier={gated} />
      ) : (
        <>
          <AlertsBanner />
          <DealerKpiStrip />
          <div role="tablist" aria-label="Dealer Desk sections" className="flex flex-wrap gap-2">
            {TABS.map(([key, label]) => (
              <button
                key={key}
                role="tab"
                aria-selected={tab === key}
                onClick={() => setTab(key)}
                className={`px-3 py-2 rounded-xl text-sm border ${
                  tab === key
                    ? "bg-violet-500/15 text-violet-200 border-violet-500/30"
                    : "bg-slate-900 border-slate-800 text-slate-300 hover:border-slate-600"
                }`}
              >
                {label}
              </button>
            ))}
          </div>
          {tab === "buy" && <BuyDeskTab />}
          {tab === "consignments" && <ConsignmentsTab />}
          {tab === "memos" && <MemosTab />}
          {tab === "customers" && <CustomersTab />}
          {tab === "wants" && <WantsTab />}
          {tab === "settings" && probe.data && <DealerSettingsTab settings={probe.data} />}
        </>
      )}
    </div>
  );
}
