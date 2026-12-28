import { useState } from "react";
import { ArrowLeft, CheckCircle2, RotateCcw, ShieldQuestion } from "lucide-react";
import triageTree from "../../data/pmdTriageTree.json";
import {
  routeCatalogCodeToField,
  type AttributionPatch,
  type TriageOutcome,
} from "../../lib/attribution";

interface TreeOption {
  label: string;
  next_node_id?: string;
  outcome?: TriageOutcome;
}

interface TreeNode {
  id: string;
  question: string;
  clues: string[];
  options: TreeOption[];
}

interface PmdTriageWizardProps {
  seriesHint?: string;
  itemTitle?: string;
  knownVarietyTitle?: string | null;
  onApplyOutcome: (patch: AttributionPatch) => void;
  onClose?: () => void;
}

const NODES = triageTree.nodes as TreeNode[];
const NODE_BY_ID = Object.fromEntries(NODES.map((n) => [n.id, n]));

/**
 * Offline-capable PMD vs. Mint Error triage decision tree grounded in
 * clean-room Error-Ref.com taxonomy.
 */
export function PmdTriageWizard({
  seriesHint = "",
  itemTitle = "",
  knownVarietyTitle = null,
  onApplyOutcome,
  onClose,
}: PmdTriageWizardProps) {
  const [history, setHistory] = useState<string[]>([]);
  const [currentId, setCurrentId] = useState<string>(triageTree.start_node_id);
  const [outcome, setOutcome] = useState<TriageOutcome | null>(null);
  const [catalogCode, setCatalogCode] = useState("");

  const node = NODE_BY_ID[currentId];

  function selectOption(opt: TreeOption) {
    if (opt.outcome) {
      setOutcome(opt.outcome);
      return;
    }
    if (opt.next_node_id && NODE_BY_ID[opt.next_node_id]) {
      setHistory((prev) => [...prev, currentId]);
      setCurrentId(opt.next_node_id);
    }
  }

  function goBack() {
    if (outcome) {
      setOutcome(null);
      return;
    }
    const prev = history[history.length - 1];
    if (prev) {
      setHistory((h) => h.slice(0, -1));
      setCurrentId(prev);
    }
  }

  function reset() {
    setHistory([]);
    setCurrentId(triageTree.start_node_id);
    setOutcome(null);
    setCatalogCode("");
  }

  function applyOutcome() {
    if (!outcome) return;
    const routed = outcome.error_classification === "DIE_VARIETY"
      ? routeCatalogCodeToField(catalogCode, seriesHint)
      : {};
    onApplyOutcome({
      attribution_status: outcome.attribution_status,
      error_classification: outcome.error_classification,
      pmd_type: outcome.pmd_type,
      ...routed,
    });
  }

  return (
    <div
      className="rounded-xl border border-slate-700 bg-slate-950/90 p-4 space-y-3"
      data-testid="pmd-triage-wizard"
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <ShieldQuestion className="h-4 w-4 text-amber-400" />
          <h3 className="text-xs font-semibold uppercase tracking-wide text-slate-100">
            PMD vs. Mint Error Triage
          </h3>
        </div>
        <div className="flex items-center gap-2">
          {(history.length > 0 || outcome) && (
            <button
              type="button"
              onClick={goBack}
              className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-slate-200"
            >
              <ArrowLeft className="h-3 w-3" /> Back
            </button>
          )}
          <button
            type="button"
            onClick={reset}
            className="inline-flex items-center gap-1 text-[11px] text-slate-400 hover:text-slate-200"
          >
            <RotateCcw className="h-3 w-3" /> Reset
          </button>
          {onClose && (
            <button
              type="button"
              onClick={onClose}
              className="text-[11px] text-slate-400 hover:text-slate-200"
            >
              Close
            </button>
          )}
        </div>
      </div>

      {(itemTitle || seriesHint) && (
        <div
          className="rounded-lg border border-slate-800 bg-slate-900/70 px-3 py-2 space-y-0.5"
          data-testid="pmd-triage-item-context"
        >
          <p className="text-[11px] font-medium text-slate-200">
            Triaging: {itemTitle || seriesHint}
          </p>
          <p className="text-[11px] text-slate-400">
            {knownVarietyTitle
              ? `Known variety: ${knownVarietyTitle}`
              : "No cataloged die varieties for this date — use to distinguish mint errors from post-mint damage."}
          </p>
        </div>
      )}

      {outcome ? (
        <div className="space-y-3">
          <div
            className={`rounded-lg border p-3 space-y-1.5 ${
              outcome.attribution_status === "PMD_RULED_OUT"
                ? "border-rose-500/30 bg-rose-500/10"
                : outcome.attribution_status === "CONFIRMED"
                  ? "border-emerald-500/30 bg-emerald-500/10"
                  : "border-amber-500/30 bg-amber-500/10"
            }`}
          >
            <div className="flex items-center gap-1.5">
              <CheckCircle2 className="h-4 w-4 text-slate-100 shrink-0" />
              <span className="text-sm font-semibold text-slate-100">{outcome.title}</span>
            </div>
            <p className="text-xs text-slate-200">{outcome.beginner_summary}</p>
            <p className="text-[11px] text-slate-300">
              <span className="font-semibold">Next step:</span> {outcome.next_action}
            </p>
            <div className="flex flex-wrap gap-1.5 pt-1 text-[10px] font-mono">
              <span className="px-1.5 py-0.5 rounded bg-slate-900/80 text-slate-200">
                status: {outcome.attribution_status}
              </span>
              <span className="px-1.5 py-0.5 rounded bg-slate-900/80 text-slate-200">
                class: {outcome.error_classification}
              </span>
              <span className="px-1.5 py-0.5 rounded bg-slate-900/80 text-slate-200">
                pmd: {outcome.pmd_type}
              </span>
            </div>
          </div>

          {outcome.error_classification === "DIE_VARIETY" && (
            <label className="block text-xs">
              <span className="text-slate-400 block mb-1">
                Optional catalog code (e.g. FS-101, VAM-14, O-101, S-1, DDO-001)
              </span>
              <input
                value={catalogCode}
                onChange={(e) => setCatalogCode(e.target.value)}
                placeholder="FS-101"
                className="w-full px-2.5 py-1.5 rounded-lg bg-slate-900 border border-slate-700 font-mono text-slate-100"
              />
            </label>
          )}

          <button
            type="button"
            onClick={applyOutcome}
            className="w-full py-2 rounded-lg bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs transition"
          >
            Apply Triage Result
          </button>
        </div>
      ) : (
        <div className="space-y-2.5">
          <p className="text-sm font-medium text-slate-100">{node.question}</p>
          {node.clues.length > 0 && (
            <ul className="list-disc pl-4 space-y-0.5 text-[11px] text-slate-400">
              {node.clues.map((clue, idx) => (
                <li key={idx}>{clue}</li>
              ))}
            </ul>
          )}
          <div className="space-y-1.5">
            {node.options.map((opt, idx) => (
              <button
                key={idx}
                type="button"
                onClick={() => selectOption(opt)}
                className="w-full text-left px-3 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 border border-slate-700 hover:border-amber-500/50 text-xs text-slate-100 transition"
              >
                {opt.label}
              </button>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
