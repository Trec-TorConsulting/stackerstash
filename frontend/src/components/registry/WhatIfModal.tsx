import { useMutation } from "@tanstack/react-query";
import { FlaskConical, X } from "lucide-react";
import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, type RegistryAlbumDetail, type WhatIfResult } from "../../lib/api";
import { GRADING_SERVICES, formatSigned } from "../../lib/registryView";
import { Modal } from "../Modal";

interface WhatIfModalProps {
  open: boolean;
  album: RegistryAlbumDetail;
  onClose: () => void;
}

const FIELD =
  "w-full rounded-xl bg-slate-950 border border-slate-800 px-3 py-2 text-sm text-slate-100";

export function WhatIfModal({ open, album, onClose }: WhatIfModalProps) {
  const [slot, setSlot] = useState("");
  const [title, setTitle] = useState("");
  const [year, setYear] = useState("");
  const [mint, setMint] = useState("");
  const [denomination, setDenomination] = useState("");
  const [service, setService] = useState("PCGS");
  const [grade, setGrade] = useState("");
  const [cost, setCost] = useState("");
  const [cac, setCac] = useState(false);
  const [epq, setEpq] = useState(false);
  const [sellReplaced, setSellReplaced] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [upgradeNeeded, setUpgradeNeeded] = useState(false);
  const [result, setResult] = useState<WhatIfResult | null>(null);

  const simulate = useMutation({
    mutationFn: () =>
      api.whatIfAlbum(album.id, {
        slot_position: slot ? Number(slot) : null,
        title,
        year,
        mint_mark: mint,
        denomination,
        grading_service: service,
        grade,
        cac,
        epq,
        cost: cost || "0",
        sell_replaced: sellReplaced,
      }),
    onSuccess: (res) => {
      setResult(res);
      setError(null);
      setUpgradeNeeded(false);
    },
    onError: (err: Error) => {
      setResult(null);
      setError(err.message || "Simulation failed.");
      setUpgradeNeeded(err instanceof ApiError && err.status === 402);
    },
  });

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!grade.trim()) {
      setError("Enter the candidate's grade (e.g. MS65).");
      return;
    }
    if (cost && (!Number.isFinite(Number(cost)) || Number(cost) < 0)) {
      setError("Cost must be a positive number.");
      return;
    }
    simulate.mutate();
  }

  return (
    <Modal
      open={open}
      onClose={onClose}
      ariaLabel="What If? upgrade simulator"
      panelClassName="w-full max-w-2xl max-h-[90vh] overflow-y-auto rounded-2xl bg-slate-900 border border-slate-800 p-5 shadow-2xl space-y-4"
    >
      <div className="flex items-start justify-between gap-3">
        <div>
          <h2 className="text-lg font-semibold flex items-center gap-2">
            <FlaskConical className="h-5 w-5 text-amber-400" /> What If? Simulator
          </h2>
          <p className="text-xs text-slate-400">
            Preview the score, average grade and net cost of adding or upgrading a slot in{" "}
            <span className="text-slate-200">{album.name}</span>. Nothing is saved.
          </p>
        </div>
        <button
          type="button"
          onClick={onClose}
          aria-label="Close What If simulator"
          className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      <form onSubmit={handleSubmit} noValidate className="grid grid-cols-2 md:grid-cols-4 gap-3" aria-label="What If candidate">
        <label className="col-span-2 text-xs text-slate-400 space-y-1">
          <span>Target slot</span>
          <select aria-label="Target slot" value={slot} onChange={(e) => setSlot(e.target.value)} className={FIELD}>
            <option value="">Auto-detect from details</option>
            {album.slots.map((s) => (
              <option key={s.position} value={s.position}>
                {s.label}
                {s.status === "OWNED" ? " (owned)" : ""}
              </option>
            ))}
          </select>
        </label>
        <label className="col-span-2 text-xs text-slate-400 space-y-1">
          <span>Title</span>
          <input aria-label="Candidate title" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="1895-O Morgan Dollar" className={FIELD} />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Year</span>
          <input aria-label="Candidate year" value={year} onChange={(e) => setYear(e.target.value)} placeholder="1895" className={FIELD} />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Mint mark</span>
          <input aria-label="Candidate mint mark" value={mint} onChange={(e) => setMint(e.target.value)} placeholder="O" className={FIELD} />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Denomination</span>
          <input aria-label="Candidate denomination" value={denomination} onChange={(e) => setDenomination(e.target.value)} placeholder="Dollar" className={FIELD} />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Grader</span>
          <select aria-label="Candidate grader" value={service} onChange={(e) => setService(e.target.value)} className={FIELD}>
            {GRADING_SERVICES.map((g) => (
              <option key={g} value={g}>
                {g === "NONE" ? "Raw" : g}
              </option>
            ))}
          </select>
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Grade</span>
          <input aria-label="Candidate grade" value={grade} onChange={(e) => setGrade(e.target.value)} placeholder="MS65" className={FIELD} />
        </label>
        <label className="text-xs text-slate-400 space-y-1">
          <span>Price ($)</span>
          <input aria-label="Candidate price" type="number" min="0" step="any" value={cost} onChange={(e) => setCost(e.target.value)} placeholder="1800" className={`${FIELD} font-mono`} />
        </label>
        <fieldset className="col-span-2 md:col-span-3 flex flex-wrap items-center gap-4 text-sm text-slate-200">
          <legend className="sr-only">Candidate options</legend>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={cac} onChange={(e) => setCac(e.target.checked)} /> CAC sticker
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={epq} onChange={(e) => setEpq(e.target.checked)} /> EPQ / PPQ
          </label>
          <label className="flex items-center gap-2">
            <input type="checkbox" checked={sellReplaced} onChange={(e) => setSellReplaced(e.target.checked)} /> Sell replaced coin
          </label>
        </fieldset>

        {error && (
          <div
            role="alert"
            className="col-span-2 md:col-span-4 p-3 rounded-xl bg-rose-500/10 border border-rose-500/30 text-rose-300 text-sm flex flex-wrap items-center justify-between gap-2"
          >
            <span>{error}</span>
            {upgradeNeeded && (
              <Link to="/settings#billing" className="px-3 py-1 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs">
                Upgrade Plan
              </Link>
            )}
          </div>
        )}

        <div className="col-span-2 md:col-span-4 flex justify-end">
          <button
            type="submit"
            disabled={simulate.isPending}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 disabled:opacity-50 text-slate-950 text-sm font-semibold"
          >
            {simulate.isPending ? "Simulating…" : "Run simulation"}
          </button>
        </div>
      </form>

      {result && (
        <section aria-label="Simulation result" className="p-4 rounded-xl bg-slate-950 border border-slate-800 space-y-3">
          <div className="text-sm text-slate-200">
            <span className="font-semibold">{result.slot_label}</span>{" "}
            <span className="text-slate-400">
              {result.is_new_slot ? "— new slot filled" : result.improves_set ? "— upgrade" : "— no improvement over your current coin"}
            </span>
          </div>
          <dl className="grid grid-cols-2 md:grid-cols-4 gap-3 text-sm">
            <ResultStat label="Set score" value={result.projected.total_score.toFixed(2)} delta={formatSigned(result.score_delta)} />
            <ResultStat label="Average grade" value={result.projected.average_grade.toFixed(2)} delta={formatSigned(result.average_grade_delta)} />
            <ResultStat label="Completion" value={`${result.projected.completion_pct.toFixed(1)}%`} delta={`${formatSigned(result.completion_delta)} pts`} />
            <ResultStat label="Grade gain" value={formatSigned(result.grade_gain)} />
          </dl>
          <div className="text-sm text-slate-300" data-testid="what-if-cost">
            Cost ${result.cost}
            {Number(result.credit) > 0 ? ` − credit for replaced coin $${result.credit}` : ""} ={" "}
            <span className="font-semibold text-amber-300">Net ${result.net_cost_delta}</span>
          </div>
          <p className="text-[11px] text-slate-500">Simulation only — no vault or album data was changed.</p>
        </section>
      )}
    </Modal>
  );
}

function ResultStat({ label, value, delta }: { label: string; value: string; delta?: string }) {
  return (
    <div>
      <dt className="text-xs text-slate-400">{label}</dt>
      <dd className="font-mono text-slate-100">
        {value}
        {delta && <span className="ml-1.5 text-xs text-emerald-300">{delta}</span>}
      </dd>
    </div>
  );
}
