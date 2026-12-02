import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowRightLeft, Lock, Scale, X } from "lucide-react";
import { useId, useState } from "react";
import { Link } from "react-router-dom";
import {
  api,
  isPlanLimitError,
  type AllocationBucket,
  type AllocationPlan,
  type GsrSwapResult,
} from "../../lib/api";
import { formatOz } from "../../lib/format";
import {
  ALLOCATION_BUCKETS,
  ALLOCATION_LABELS,
  SWAP_METALS,
  isPlannerLocked,
  sumTargets,
  targetsAreValid,
  toNumber,
  type TierInfo,
} from "../../lib/portfolioChart";
import { formatMoney } from "../../lib/valuationView";
import { Modal } from "../Modal";

interface AllocationPlannerDrawerProps {
  open: boolean;
  onClose: () => void;
  workspaceId: string;
  currency: string;
  /** USD -> display currency multiplier (planner values are USD). */
  fxRate: number;
  canEdit: boolean;
  billing?: TierInfo | null;
}

const ACTION_STYLES: Record<string, string> = {
  ADD: "bg-emerald-500/10 text-emerald-300 border-emerald-500/30",
  REDUCE: "bg-rose-500/10 text-rose-300 border-rose-500/30",
  HOLD: "bg-slate-800 text-slate-400 border-slate-700",
};

function targetInputs(plan: AllocationPlan | undefined): Record<string, string> {
  const out: Record<string, string> = {};
  for (const b of ALLOCATION_BUCKETS) {
    const n = toNumber(plan?.targets?.[b]);
    out[b] = n === null || n === 0 ? "" : String(n);
  }
  return out;
}

export function AllocationPlannerDrawer({
  open,
  onClose,
  workspaceId,
  currency,
  fxRate,
  canEdit,
  billing,
}: AllocationPlannerDrawerProps) {
  const id = useId();
  const qc = useQueryClient();
  const planKey = ["allocation-plan", workspaceId];
  const locked = isPlannerLocked(billing);

  const {
    data: plan,
    isLoading,
    isError,
    error,
  } = useQuery({
    queryKey: planKey,
    queryFn: () => api.getAllocationPlan(),
    enabled: open && !locked,
    retry: false,
  });

  // `null` = untouched, show server targets; otherwise the user's in-progress edits.
  const [edited, setEdited] = useState<Record<string, string> | null>(null);
  const inputs = edited ?? targetInputs(plan);
  const total = sumTargets(inputs);
  const valid = targetsAreValid(inputs);

  const save = useMutation({
    mutationFn: () => {
      const payload: Record<string, string> = {};
      for (const [k, v] of Object.entries(inputs)) {
        if (toNumber(v) !== null && toNumber(v) !== 0) payload[k] = String(toNumber(v));
      }
      return api.saveAllocationTargets(payload);
    },
    onSuccess: (next) => {
      qc.setQueryData(planKey, next);
      setEdited(null);
    },
  });

  const [swap, setSwap] = useState({
    from_metal: "SILVER",
    to_metal: "GOLD",
    oz_to_swap: "100",
    dealer_buy_spread_pct: "3",
    dealer_sell_spread_pct: "3",
  });
  const [swapResult, setSwapResult] = useState<GsrSwapResult | null>(null);
  const simulate = useMutation({
    mutationFn: () => api.simulateGsrSwap(swap),
    onSuccess: setSwapResult,
  });

  const paywalled = locked || (isError && isPlanLimitError(error));
  const money = (usd: string | number | null | undefined) => {
    const n = toNumber(usd);
    return n === null ? "—" : formatMoney(n * fxRate, currency);
  };
  const swapValid = (toNumber(swap.oz_to_swap) ?? 0) > 0 && swap.from_metal !== swap.to_metal;
  const inputClass =
    "w-full rounded-lg bg-slate-950 border border-slate-800 px-2.5 py-1.5 text-sm text-slate-100 font-mono";

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabelledBy={`${id}-title`}
      backdropClassName="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-sm flex justify-end"
      panelClassName="h-full w-full max-w-lg overflow-y-auto bg-slate-900 border-l border-slate-800 p-5 shadow-2xl"
    >
      <div className="flex items-center justify-between mb-4">
        <h2 id={`${id}-title`} className="flex items-center gap-2 text-base font-semibold text-slate-100">
          <Scale className="h-4 w-4 text-amber-400" />
          Target Allocation &amp; GSR Swap
        </h2>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close allocation planner"
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {paywalled ? (
        <div
          role="status"
          data-testid="planner-paywall"
          className="flex flex-col items-center gap-2 py-12 text-center text-sm text-slate-300"
        >
          <Lock className="h-5 w-5 text-amber-400" aria-hidden="true" />
          <p>The allocation planner and GSR swap simulator are part of the Plus plan.</p>
          <Link to="/settings?tab=billing" className="text-xs font-semibold text-amber-400 hover:text-amber-300">
            Upgrade to unlock
          </Link>
        </div>
      ) : (
        <div className="space-y-6">
          <section aria-label="Target allocation">
            <h3 className="text-sm font-semibold text-slate-200 mb-2">Target allocation</h3>
            <div className="grid grid-cols-2 gap-3">
              {ALLOCATION_BUCKETS.map((b: AllocationBucket) => (
                <div key={b}>
                  <label htmlFor={`${id}-t-${b}`} className="block text-xs text-slate-400 mb-1">
                    {ALLOCATION_LABELS[b]} %
                  </label>
                  <input
                    id={`${id}-t-${b}`}
                    type="number"
                    min={0}
                    max={100}
                    step="0.01"
                    inputMode="decimal"
                    disabled={!canEdit}
                    value={inputs[b]}
                    onChange={(e) => setEdited({ ...inputs, [b]: e.target.value })}
                    className={inputClass}
                  />
                </div>
              ))}
            </div>
            <div className="mt-3 flex items-center justify-between gap-3 text-xs">
              <span
                data-testid="target-total"
                className={valid ? "text-emerald-300" : "text-amber-300"}
              >
                Total {total.toFixed(2)}% {valid ? "" : "(must equal 100%)"}
              </span>
              {canEdit ? (
                <button
                  type="button"
                  disabled={!valid || save.isPending}
                  onClick={() => save.mutate()}
                  className="px-3 py-1.5 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 text-xs font-semibold disabled:opacity-50 cursor-pointer"
                >
                  {save.isPending ? "Saving…" : "Save targets"}
                </button>
              ) : (
                <span className="text-slate-500">Read-only access</span>
              )}
            </div>
            {save.isError && (
              <p role="alert" className="mt-2 text-xs text-rose-300">
                {save.error instanceof Error ? save.error.message : "Could not save targets."}
              </p>
            )}
          </section>

          <section aria-label="Allocation drift">
            <h3 className="text-sm font-semibold text-slate-200 mb-2">Current vs. target</h3>
            {isLoading ? (
              <div className="h-32 rounded-xl bg-slate-950 animate-pulse" />
            ) : isError ? (
              <p role="alert" className="text-sm text-rose-300">
                Unable to load allocation data.
              </p>
            ) : (
              <div className="space-y-2" data-testid="drift-rows">
                {plan?.rows.map((r) => (
                  <div
                    key={r.bucket}
                    data-testid={`drift-${r.bucket}`}
                    className="p-3 rounded-xl bg-slate-950 border border-slate-800/80"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-sm font-medium text-slate-100">{ALLOCATION_LABELS[r.bucket]}</span>
                      <span
                        className={`text-[10px] font-semibold uppercase px-2 py-0.5 rounded-full border ${ACTION_STYLES[r.action]}`}
                      >
                        {r.action}
                      </span>
                    </div>
                    <div className="mt-1 flex items-center justify-between text-xs font-mono text-slate-400">
                      <span>
                        {Number(r.current_pct).toFixed(1)}% now → {Number(r.target_pct).toFixed(1)}% target
                      </span>
                      <span>{money(r.current_value)}</span>
                    </div>
                    {plan?.has_targets && r.action !== "HOLD" && (
                      <div className="mt-1 text-xs font-mono text-slate-300">
                        {Number(r.drift_value) > 0 ? "Over" : "Under"} by {money(Math.abs(Number(r.drift_value)))}
                        {r.drift_fine_troy_oz !== null &&
                          ` (${formatOz(Math.abs(Number(r.drift_fine_troy_oz)))})`}
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </section>

          <section aria-label="GSR swap simulator">
            <h3 className="flex items-center gap-1.5 text-sm font-semibold text-slate-200 mb-2">
              <ArrowRightLeft className="h-3.5 w-3.5 text-amber-400" />
              GSR swap simulator
            </h3>
            <div className="grid grid-cols-2 gap-3">
              <div>
                <label htmlFor={`${id}-from`} className="block text-xs text-slate-400 mb-1">
                  Swap from
                </label>
                <select
                  id={`${id}-from`}
                  value={swap.from_metal}
                  onChange={(e) => setSwap({ ...swap, from_metal: e.target.value })}
                  className={inputClass}
                >
                  {SWAP_METALS.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label htmlFor={`${id}-to`} className="block text-xs text-slate-400 mb-1">
                  Swap to
                </label>
                <select
                  id={`${id}-to`}
                  value={swap.to_metal}
                  onChange={(e) => setSwap({ ...swap, to_metal: e.target.value })}
                  className={inputClass}
                >
                  {SWAP_METALS.map((m) => (
                    <option key={m} value={m}>
                      {m}
                    </option>
                  ))}
                </select>
              </div>
              <div className="col-span-2">
                <label htmlFor={`${id}-oz`} className="block text-xs text-slate-400 mb-1">
                  Ounces to swap (ozt)
                </label>
                <input
                  id={`${id}-oz`}
                  type="number"
                  min={0}
                  step="any"
                  value={swap.oz_to_swap}
                  onChange={(e) => setSwap({ ...swap, oz_to_swap: e.target.value })}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor={`${id}-buy`} className="block text-xs text-slate-400 mb-1">
                  Dealer buy spread %
                </label>
                <input
                  id={`${id}-buy`}
                  type="number"
                  min={0}
                  max={49}
                  step="0.1"
                  value={swap.dealer_buy_spread_pct}
                  onChange={(e) => setSwap({ ...swap, dealer_buy_spread_pct: e.target.value })}
                  className={inputClass}
                />
              </div>
              <div>
                <label htmlFor={`${id}-sell`} className="block text-xs text-slate-400 mb-1">
                  Dealer sell spread %
                </label>
                <input
                  id={`${id}-sell`}
                  type="number"
                  min={0}
                  max={49}
                  step="0.1"
                  value={swap.dealer_sell_spread_pct}
                  onChange={(e) => setSwap({ ...swap, dealer_sell_spread_pct: e.target.value })}
                  className={inputClass}
                />
              </div>
            </div>
            <button
              type="button"
              disabled={!swapValid || simulate.isPending}
              onClick={() => simulate.mutate()}
              className="mt-3 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-semibold text-slate-100 disabled:opacity-50 cursor-pointer"
            >
              {simulate.isPending ? "Simulating…" : "Simulate swap"}
            </button>
            {simulate.isError && (
              <p role="alert" className="mt-2 text-xs text-rose-300">
                {simulate.error instanceof Error ? simulate.error.message : "Simulation failed."}
              </p>
            )}
            {swapResult && (
              <dl
                data-testid="swap-result"
                className="mt-3 grid grid-cols-2 gap-x-3 gap-y-1.5 p-3 rounded-xl bg-slate-950 border border-slate-800 text-xs"
              >
                <dt className="text-slate-400">Net {swapResult.to_metal} received</dt>
                <dd data-testid="swap-net-oz" className="text-right font-mono font-semibold text-amber-300">
                  {formatOz(swapResult.net_to_oz)}
                </dd>
                <dt className="text-slate-400">Before spreads</dt>
                <dd className="text-right font-mono text-slate-200">{formatOz(swapResult.ideal_to_oz)}</dd>
                <dt className="text-slate-400">Spread cost</dt>
                <dd className="text-right font-mono text-rose-300">
                  {formatOz(swapResult.spread_loss_to_oz)} ({money(swapResult.spread_loss_usd)})
                </dd>
                <dt className="text-slate-400">Sale proceeds</dt>
                <dd className="text-right font-mono text-slate-200">{money(swapResult.proceeds_usd)}</dd>
                {swapResult.current_gsr && (
                  <>
                    <dt className="text-slate-400">Current GSR</dt>
                    <dd className="text-right font-mono text-slate-200">{swapResult.current_gsr}:1</dd>
                  </>
                )}
                {swapResult.breakeven_gsr && (
                  <>
                    <dt className="text-slate-400">Breakeven GSR</dt>
                    <dd data-testid="swap-breakeven" className="text-right font-mono text-slate-200">
                      {swapResult.breakeven_gsr_direction === "AT_OR_BELOW" ? "≤" : "≥"} {swapResult.breakeven_gsr}:1
                    </dd>
                  </>
                )}
                {swapResult.exceeds_holdings && (
                  <div className="col-span-2 text-amber-300">
                    You hold only {formatOz(swapResult.held_fine_troy_oz)} of {swapResult.from_metal}.
                  </div>
                )}
              </dl>
            )}
          </section>
        </div>
      )}
    </Modal>
  );
}
