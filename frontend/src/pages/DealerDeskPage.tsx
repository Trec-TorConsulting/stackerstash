import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Briefcase, Lock } from "lucide-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link } from "react-router-dom";
import { useToast } from "../components/ToastProvider";
import { ApiError, api, type PlanSummary } from "../lib/api";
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
} from "../lib/dealerApi";

const FIELD = "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";
const BTN =
  "px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-40";
const BTN_SECONDARY =
  "px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-slate-100 text-xs font-medium disabled:opacity-40";

type TabKey = "buy" | "consignments" | "memos" | "customers" | "wants";

const TABS: Array<[TabKey, string]> = [
  ["buy", "Buy Desk"],
  ["consignments", "Consignments"],
  ["memos", "Memos"],
  ["customers", "Customers"],
  ["wants", "Want Lists"],
];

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

function errorMessage(err: unknown, fallback: string): string {
  return err instanceof Error && err.message ? err.message : fallback;
}

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="p-4 rounded-2xl bg-slate-900 border border-slate-800 space-y-3">
      <h2 className="text-sm font-semibold text-slate-100">{title}</h2>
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
  const [preview, setPreview] = useState<BuyDeskCalculation | null>(null);

  const tickets = useQuery({ queryKey: ["dealer", "tickets"], queryFn: () => dealerApi.listBuyTickets() });

  const calcMut = useMutation({
    mutationFn: () => dealerApi.calculate({ lines: lines.map(toLineInput) }),
    onSuccess: setPreview,
    onError: (err) => toast.error(errorMessage(err, "Unable to calculate payout.")),
  });

  const commitMut = useMutation({
    mutationFn: () =>
      dealerApi.createBuyTicket({
        lines: lines.map(toLineInput),
        customer: { name: sellerName.trim(), phone: sellerPhone.trim(), customer_type: "SELLER" },
        hold_days: holdDays.trim() === "" ? null : Number(holdDays),
      }),
    onSuccess: (ticket) => {
      toast.success(`Buy ticket saved: ${formatMoney(ticket.total_payout)} paid out.`);
      notifyWantListMatches(toast, ticket.want_list_matches);
      setLines([{ kind: "SCRAP_GOLD", values: {} }]);
      setPreview(null);
      setSellerName("");
      setSellerPhone("");
      setHoldDays("");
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
      <Section title="New buy ticket">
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
              <li key={t.id} className="py-2 flex flex-wrap justify-between gap-2">
                <span>
                  {t.customer_name || "Walk-in"} · {t.lines.length} line{t.lines.length === 1 ? "" : "s"}
                </span>
                <span className="font-mono">{formatMoney(t.total_payout)}</span>
                <span className="text-slate-400">
                  {t.hold_until ? `Hold until ${new Date(t.hold_until).toLocaleDateString()}` : "No hold"}
                  {t.compliance_complete ? "" : " · ID incomplete"}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Section>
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

  return (
    <li className="py-2 space-y-1.5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="font-medium text-slate-100">{row.item_title}</span>
        <span className="text-slate-400">
          {row.customer_name} · {row.status.replace("_", " ")}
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
  const [reserve, setReserve] = useState("");
  const list = useQuery({ queryKey: ["dealer", "consignments"], queryFn: () => dealerApi.listConsignments() });

  const createMut = useMutation({
    mutationFn: () =>
      dealerApi.createConsignment({
        customer_id: customerId,
        item_id: itemId,
        commission_pct: commission || undefined,
        reserve_price: reserve || undefined,
      }),
    onSuccess: () => {
      toast.success("Consignment agreement created.");
      setItemId("");
      setCommission("");
      setReserve("");
      void qc.invalidateQueries({ queryKey: ["dealer"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to create consignment.")),
  });

  return (
    <div className="space-y-4">
      <Section title="Take in a consignment">
        <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
          <CustomerSelect value={customerId} onChange={setCustomerId} label="Consignor" />
          <ItemSelect value={itemId} onChange={setItemId} />
          <input
            aria-label="Commission %"
            placeholder="Commission %"
            className={FIELD}
            value={commission}
            onChange={(e) => setCommission(e.target.value)}
          />
          <input
            aria-label="Reserve price"
            placeholder="Reserve price"
            className={FIELD}
            value={reserve}
            onChange={(e) => setReserve(e.target.value)}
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
      <Section title="Consignment ledger">
        {(list.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-400">No consignments yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {(list.data ?? []).map((row) => (
              <ConsignmentRow key={row.id} row={row} />
            ))}
          </ul>
        )}
      </Section>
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
  const list = useQuery({ queryKey: ["dealer", "memos"], queryFn: () => dealerApi.listMemos() });
  const refresh = () => {
    void qc.invalidateQueries({ queryKey: ["dealer"] });
    void qc.invalidateQueries({ queryKey: ["items"] });
  };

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
        <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
          <CustomerSelect value={customerId} onChange={setCustomerId} label="Memo dealer" />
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
        {(list.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-400">No memos yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {(list.data ?? []).map((m) => (
              <li key={m.id} className="py-2 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-slate-100">{m.item_title}</span>
                  <span className="text-slate-400">
                    {m.customer_name} · due {m.due_date} · {m.status}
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
    </div>
  );
}

// ---------------------------------------------------------------------------
// Customers (CRM)
// ---------------------------------------------------------------------------

function CustomersTab() {
  const qc = useQueryClient();
  const toast = useToast();
  const [name, setName] = useState("");
  const [phone, setPhone] = useState("");
  const [email, setEmail] = useState("");
  const [type, setType] = useState("BUYER");
  const list = useCustomers();

  const createMut = useMutation({
    mutationFn: () => dealerApi.createCustomer({ name: name.trim(), phone, email, customer_type: type }),
    onSuccess: (c) => {
      toast.success(`Added ${c.name}.`);
      setName("");
      setPhone("");
      setEmail("");
      void qc.invalidateQueries({ queryKey: ["dealer", "customers"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to add customer.")),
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
        <div className="grid grid-cols-1 md:grid-cols-5 gap-2">
          <input aria-label="Customer name" placeholder="Name" className={FIELD} value={name} onChange={(e) => setName(e.target.value)} />
          <input aria-label="Customer phone" placeholder="Phone" className={FIELD} value={phone} onChange={(e) => setPhone(e.target.value)} />
          <input aria-label="Customer email" placeholder="Email" className={FIELD} value={email} onChange={(e) => setEmail(e.target.value)} />
          <select aria-label="Customer type" className={FIELD} value={type} onChange={(e) => setType(e.target.value)}>
            {["BUYER", "SELLER", "CONSIGNOR", "WHOLESALE"].map((t) => (
              <option key={t} value={t}>
                {t}
              </option>
            ))}
          </select>
          <button type="button" className={BTN} disabled={!name.trim() || createMut.isPending} onClick={() => createMut.mutate()}>
            Add customer
          </button>
        </div>
      </Section>
      <Section title="Customers">
        {(list.data ?? []).length === 0 ? (
          <p className="text-xs text-slate-400">No customers yet.</p>
        ) : (
          <ul className="divide-y divide-slate-800 text-xs">
            {(list.data ?? []).map((c) => (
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
                <button type="button" className={BTN_SECONDARY} onClick={() => deleteMut.mutate(c)}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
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
      });
    },
    onSuccess: () => {
      toast.success("Want list saved. New intake will be matched automatically.");
      setSeries("");
      setYearMin("");
      setYearMax("");
      setGradeMin("");
      setMaxPrice("");
      void qc.invalidateQueries({ queryKey: ["dealer", "wants"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to save want list.")),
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
    onSuccess: (matches) => {
      if (notifyWantListMatches(toast, matches) === 0) toast.info("No vault items match your customers' want lists.");
    },
    onError: (err) => toast.error(errorMessage(err, "Unable to scan for matches.")),
  });

  return (
    <div className="space-y-4">
      <Section title="Add a customer want">
        <div className="grid grid-cols-2 md:grid-cols-7 gap-2">
          <CustomerSelect value={customerId} onChange={setCustomerId} />
          <input aria-label="Want series" placeholder="Series (e.g. Morgan)" className={FIELD} value={series} onChange={(e) => setSeries(e.target.value)} />
          <input aria-label="Want year from" placeholder="Year from" className={FIELD} value={yearMin} onChange={(e) => setYearMin(e.target.value)} />
          <input aria-label="Want year to" placeholder="Year to" className={FIELD} value={yearMax} onChange={(e) => setYearMax(e.target.value)} />
          <input aria-label="Want minimum grade" placeholder="Min grade (e.g. 63)" className={FIELD} value={gradeMin} onChange={(e) => setGradeMin(e.target.value)} />
          <input aria-label="Want max price" placeholder="Max price" className={FIELD} value={maxPrice} onChange={(e) => setMaxPrice(e.target.value)} />
          <button type="button" className={BTN} disabled={!customerId || createMut.isPending} onClick={() => createMut.mutate()}>
            Save want
          </button>
        </div>
      </Section>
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
                <button type="button" className={BTN_SECONDARY} onClick={() => deleteMut.mutate(w.id)}>
                  Remove
                </button>
              </li>
            ))}
          </ul>
        )}
      </Section>
    </div>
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
        </>
      )}
    </div>
  );
}
