import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState, type FormEvent } from "react";
import { useToast } from "../ToastProvider";
import {
  posApi,
  type PosSettings,
  type SpreadRule,
  type TvBoard,
} from "../../lib/posApi";
import { encodeCost } from "../../lib/posCipher";
import { formatUsd } from "../../lib/posMoney";
import type { StateTaxRule } from "../../lib/posTax";
import { BTN, BTN_DANGER, BTN_SECONDARY, FIELD, Section, errorMessage } from "./posUi";

// ---------------------------------------------------------------------------
// Shop settings: cost cipher, state / tax, surcharge, receipt
// ---------------------------------------------------------------------------

export function PosSettingsForm({
  settings,
  rules,
  onSaved,
}: {
  settings: PosSettings;
  rules: StateTaxRule[];
  onSaved: (s: PosSettings) => void;
}) {
  const toast = useToast();
  const [form, setForm] = useState({
    shop_name: settings.shop_name,
    cost_cipher: settings.cost_cipher,
    default_state_code: settings.default_state_code,
    local_tax_rate: settings.local_tax_rate,
    card_surcharge_pct: settings.card_surcharge_pct,
    receipt_footer: settings.receipt_footer,
  });
  const save = useMutation({
    mutationFn: () => posApi.updateSettings(form),
    onSuccess: (s) => {
      toast.success("POS settings saved.");
      onSaved(s);
    },
    onError: (err) => toast.error(errorMessage(err, "Could not save settings.")),
  });
  const preview = (() => {
    try {
      return encodeCost("145.00", form.cost_cipher);
    } catch (err) {
      return errorMessage(err, "");
    }
  })();
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm({ ...form, [key]: e.target.value });

  return (
    <Section title="Shop & tax settings">
      <form
        className="grid gap-3 sm:grid-cols-2"
        onSubmit={(e: FormEvent) => {
          e.preventDefault();
          save.mutate();
        }}
      >
        <label className="text-[11px] text-slate-400 space-y-1">
          Shop name
          <input aria-label="Shop name" className={FIELD} value={form.shop_name} onChange={set("shop_name")} />
        </label>
        <label className="text-[11px] text-slate-400 space-y-1">
          Cost cipher (10 unique letters, maps 1-9,0)
          <input
            aria-label="Cost cipher"
            className={FIELD}
            maxLength={10}
            value={form.cost_cipher}
            onChange={set("cost_cipher")}
          />
          <span className="text-amber-300">$145.00 → {preview}</span>
        </label>
        <label className="text-[11px] text-slate-400 space-y-1">
          Shop state
          <select
            aria-label="Default state"
            className={FIELD}
            value={form.default_state_code}
            onChange={set("default_state_code")}
          >
            <option value="">None</option>
            {rules.map((r) => (
              <option key={r.state_code} value={r.state_code}>
                {r.state_code} — {r.state_name}
              </option>
            ))}
          </select>
        </label>
        <label className="text-[11px] text-slate-400 space-y-1">
          Local sales tax rate (%)
          <input
            aria-label="Local tax rate"
            className={FIELD}
            inputMode="decimal"
            value={form.local_tax_rate}
            onChange={set("local_tax_rate")}
          />
        </label>
        <label className="text-[11px] text-slate-400 space-y-1">
          Card surcharge (%)
          <input
            aria-label="Card surcharge"
            className={FIELD}
            inputMode="decimal"
            value={form.card_surcharge_pct}
            onChange={set("card_surcharge_pct")}
          />
        </label>
        <label className="text-[11px] text-slate-400 space-y-1">
          Receipt footer
          <input
            aria-label="Receipt footer"
            className={FIELD}
            value={form.receipt_footer}
            onChange={set("receipt_footer")}
          />
        </label>
        <div className="sm:col-span-2">
          <button type="submit" className={BTN} disabled={save.isPending}>
            Save settings
          </button>
        </div>
      </form>
    </Section>
  );
}

// ---------------------------------------------------------------------------
// Staff PIN profiles
// ---------------------------------------------------------------------------

export function StaffManager() {
  const qc = useQueryClient();
  const toast = useToast();
  const staff = useQuery({ queryKey: ["pos", "staff"], queryFn: () => posApi.listStaff() });
  const [name, setName] = useState("");
  const [pin, setPin] = useState("");
  const [role, setRole] = useState("STAFF");
  const [resetFor, setResetFor] = useState<string | null>(null);
  const [newPin, setNewPin] = useState("");
  const refresh = () => qc.invalidateQueries({ queryKey: ["pos", "staff"] });
  const fail = (err: unknown) => toast.error(errorMessage(err, "Staff update failed."));

  const create = useMutation({
    mutationFn: () => posApi.createStaff({ display_name: name, pin, role }),
    onSuccess: () => {
      toast.success("Staff member added.");
      setName("");
      setPin("");
      void refresh();
    },
    onError: fail,
  });
  const update = useMutation({
    mutationFn: (v: { id: string; body: { pin?: string; role?: string; is_active?: boolean } }) =>
      posApi.updateStaff(v.id, v.body),
    onSuccess: () => {
      setResetFor(null);
      setNewPin("");
      void refresh();
    },
    onError: fail,
  });

  return (
    <Section title="Staff PINs">
      <form
        className="flex flex-wrap gap-2"
        onSubmit={(e) => {
          e.preventDefault();
          create.mutate();
        }}
      >
        <input aria-label="Staff name" className={`${FIELD} w-40`} placeholder="Name" value={name} onChange={(e) => setName(e.target.value)} />
        <input
          aria-label="Staff PIN"
          className={`${FIELD} w-28`}
          type="password"
          inputMode="numeric"
          maxLength={6}
          placeholder="PIN (4-6)"
          value={pin}
          onChange={(e) => setPin(e.target.value.replace(/\D/g, ""))}
        />
        <select aria-label="Staff role" className={`${FIELD} w-32`} value={role} onChange={(e) => setRole(e.target.value)}>
          <option value="STAFF">Staff</option>
          <option value="MANAGER">Manager</option>
        </select>
        <button type="submit" className={BTN} disabled={create.isPending}>
          Add staff
        </button>
      </form>
      <ul className="divide-y divide-slate-800">
        {(staff.data ?? []).map((s) => (
          <li key={s.id} className="py-2 flex flex-wrap items-center gap-2 text-sm text-slate-200">
            <span className="flex-1">
              {s.display_name} <span className="text-[11px] text-slate-500">{s.role}</span>
            </span>
            {resetFor === s.id ? (
              <>
                <input
                  aria-label={`New PIN for ${s.display_name}`}
                  className={`${FIELD} w-28`}
                  type="password"
                  inputMode="numeric"
                  maxLength={6}
                  value={newPin}
                  onChange={(e) => setNewPin(e.target.value.replace(/\D/g, ""))}
                />
                <button type="button" className={BTN} onClick={() => update.mutate({ id: s.id, body: { pin: newPin } })}>
                  Save PIN
                </button>
              </>
            ) : (
              <button type="button" className={BTN_SECONDARY} onClick={() => setResetFor(s.id)}>
                Reset PIN
              </button>
            )}
            <button
              type="button"
              className={BTN_SECONDARY}
              onClick={() =>
                update.mutate({ id: s.id, body: { role: s.role === "MANAGER" ? "STAFF" : "MANAGER" } })
              }
            >
              Make {s.role === "MANAGER" ? "Staff" : "Manager"}
            </button>
            <button
              type="button"
              className={BTN_DANGER}
              onClick={() => update.mutate({ id: s.id, body: { is_active: false } })}
            >
              Deactivate
            </button>
          </li>
        ))}
      </ul>
    </Section>
  );
}

// ---------------------------------------------------------------------------
// TV boards
// ---------------------------------------------------------------------------

const METALS = ["GOLD", "SILVER", "PLATINUM", "PALLADIUM", "COPPER"];

const blankRule = (): SpreadRule => ({
  label: "",
  metal: "SILVER",
  display: "USD",
  ozt_per_unit: "1",
  buy_pct: "100",
  sell_pct: "100",
  buy_premium: "0",
  sell_premium: "0",
});

function BoardEditor({ board, onChanged }: { board: TvBoard; onChanged: () => void }) {
  const toast = useToast();
  const [title, setTitle] = useState(board.title);
  const [theme, setTheme] = useState(board.theme);
  const [rules, setRules] = useState<SpreadRule[]>(board.spread_rules);
  const link = `${window.location.origin}${board.public_path}`;
  const fail = (err: unknown) => toast.error(errorMessage(err, "Board update failed."));
  const save = useMutation({
    mutationFn: () => posApi.updateBoard(board.id, { title, theme, spread_rules: rules }),
    onSuccess: () => {
      toast.success("TV board saved.");
      onChanged();
    },
    onError: fail,
  });
  const rotate = useMutation({
    mutationFn: () => posApi.rotateBoardToken(board.id),
    onSuccess: () => {
      toast.success("New link issued; the old link no longer works.");
      onChanged();
    },
    onError: fail,
  });
  const remove = useMutation({
    mutationFn: () => posApi.deleteBoard(board.id),
    onSuccess: onChanged,
    onError: fail,
  });
  const patchRule = (i: number, patch: Partial<SpreadRule>) =>
    setRules(rules.map((r, idx) => (idx === i ? { ...r, ...patch } : r)));

  async function copyLink() {
    try {
      await navigator.clipboard.writeText(link);
      toast.success("TV board link copied.");
    } catch {
      toast.info(link);
    }
  }

  return (
    <div className="rounded-xl border border-slate-800 p-3 space-y-2">
      <div className="flex flex-wrap gap-2">
        <input aria-label="Board title" className={`${FIELD} flex-1 min-w-[10rem]`} value={title} onChange={(e) => setTitle(e.target.value)} />
        <select aria-label="Board theme" className={`${FIELD} w-28`} value={theme} onChange={(e) => setTheme(e.target.value as "dark" | "light")}>
          <option value="dark">Dark</option>
          <option value="light">Light</option>
        </select>
      </div>
      {rules.map((r, i) => (
        <div key={i} className="grid gap-1 grid-cols-2 sm:grid-cols-8 items-end text-[11px] text-slate-400">
          <input aria-label={`Tile ${i + 1} label`} className={`${FIELD} sm:col-span-2`} placeholder="e.g. 90% Silver" value={r.label} onChange={(e) => patchRule(i, { label: e.target.value })} />
          <select aria-label={`Tile ${i + 1} metal`} className={FIELD} value={r.metal} onChange={(e) => patchRule(i, { metal: e.target.value })}>
            {METALS.map((m) => (
              <option key={m}>{m}</option>
            ))}
          </select>
          <select aria-label={`Tile ${i + 1} display`} className={FIELD} value={r.display} onChange={(e) => patchRule(i, { display: e.target.value as "USD" | "X_FACE" })}>
            <option value="USD">$ price</option>
            <option value="X_FACE">x face</option>
          </select>
          <input aria-label={`Tile ${i + 1} ozt per unit`} className={FIELD} placeholder="ozt/unit" value={r.ozt_per_unit} onChange={(e) => patchRule(i, { ozt_per_unit: e.target.value })} />
          <input aria-label={`Tile ${i + 1} buy percent`} className={FIELD} placeholder="Buy %" value={r.buy_pct} onChange={(e) => patchRule(i, { buy_pct: e.target.value })} />
          <input aria-label={`Tile ${i + 1} sell percent`} className={FIELD} placeholder="Sell %" value={r.sell_pct} onChange={(e) => patchRule(i, { sell_pct: e.target.value })} />
          <button type="button" className={BTN_DANGER} onClick={() => setRules(rules.filter((_, idx) => idx !== i))}>
            Remove
          </button>
        </div>
      ))}
      <div className="flex flex-wrap gap-2">
        <button type="button" className={BTN_SECONDARY} onClick={() => setRules([...rules, blankRule()])}>
          Add tile
        </button>
        <button type="button" className={BTN} disabled={save.isPending} onClick={() => save.mutate()}>
          Save board
        </button>
        <button type="button" className={BTN_SECONDARY} onClick={() => void copyLink()}>
          Copy link
        </button>
        <a className={BTN_SECONDARY} href={board.public_path} target="_blank" rel="noreferrer">
          Open board
        </a>
        <button type="button" className={BTN_SECONDARY} onClick={() => rotate.mutate()}>
          Rotate link
        </button>
        <button type="button" className={BTN_DANGER} onClick={() => remove.mutate()}>
          Delete
        </button>
      </div>
    </div>
  );
}

export function TvBoardManager() {
  const qc = useQueryClient();
  const toast = useToast();
  const boards = useQuery({ queryKey: ["pos", "boards"], queryFn: () => posApi.listBoards() });
  const refresh = () => qc.invalidateQueries({ queryKey: ["pos", "boards"] });
  const create = useMutation({
    mutationFn: () => posApi.createBoard({ title: "Live Spot Prices" }),
    onSuccess: () => void refresh(),
    onError: (err) => toast.error(errorMessage(err, "Could not create board.")),
  });
  return (
    <Section
      title="Live shop TV boards"
      aside={
        <button type="button" className={BTN} onClick={() => create.mutate()}>
          New board
        </button>
      }
    >
      <p className="text-xs text-slate-500">
        Public, token-scoped displays: only spot prices, GSR and the Buy/Sell spreads below are exposed, never vault data.
      </p>
      {(boards.data ?? []).map((b) => (
        <BoardEditor key={`${b.id}:${b.public_token}`} board={b} onChanged={() => void refresh()} />
      ))}
    </Section>
  );
}

// ---------------------------------------------------------------------------
// Manager review queue & audit trail
// ---------------------------------------------------------------------------

export function ReviewQueue({ staffToken }: { staffToken?: string | null }) {
  const qc = useQueryClient();
  const toast = useToast();
  const rows = useQuery({
    queryKey: ["pos", "review"],
    queryFn: () => posApi.listTransactions("NEEDS_REVIEW"),
  });
  const resolve = useMutation({
    mutationFn: (id: string) => posApi.resolveTransaction(id, "Reviewed at counter", staffToken),
    onSuccess: () => {
      toast.success("Transaction resolved.");
      void qc.invalidateQueries({ queryKey: ["pos", "review"] });
    },
    onError: (err) => toast.error(errorMessage(err, "Could not resolve the transaction.")),
  });
  const list = rows.data ?? [];
  return (
    <Section title={`Needs manager review (${list.length})`}>
      {list.length === 0 ? (
        <p className="text-xs text-slate-500">No conflicts: offline double-sells and tax mismatches appear here.</p>
      ) : (
        <ul className="divide-y divide-slate-800">
          {list.map((t) => (
            <li key={t.id} className="py-2 flex flex-wrap items-center gap-2 text-xs text-slate-300">
              <span className="font-medium text-slate-100">{formatUsd(t.total)}</span>
              <span>{t.lines.map((l) => l.description).join(", ")}</span>
              <span className="text-amber-300">
                {[...t.flags, ...t.lines.map((l) => l.conflict).filter(Boolean)].join(", ")}
              </span>
              <button type="button" className={BTN_SECONDARY} onClick={() => resolve.mutate(t.id)}>
                Resolve
              </button>
            </li>
          ))}
        </ul>
      )}
    </Section>
  );
}

export function AuditLogPanel() {
  const rows = useQuery({ queryKey: ["pos", "audit"], queryFn: () => posApi.listAudit() });
  return (
    <Section title="Staff audit trail (append-only)">
      <ul className="space-y-1 text-xs text-slate-300 max-h-64 overflow-auto">
        {(rows.data ?? []).map((r) => (
          <li key={r.id}>
            <span className="text-slate-500">{new Date(r.created_at).toLocaleString()}</span>{" "}
            <b>{r.staff_name || "unverified"}</b> · {r.action}
            {r.target_id ? ` · ${r.target_id.slice(0, 8)}` : ""}
          </li>
        ))}
      </ul>
    </Section>
  );
}
