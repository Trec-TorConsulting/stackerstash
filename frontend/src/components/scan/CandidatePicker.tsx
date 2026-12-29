export interface CorpusCandidateOption {
  issue_id: string;
  title: string;
  category?: string;
  distinguishing_features?: string;
  score?: number;
}

interface CandidatePickerProps {
  candidates: CorpusCandidateOption[];
  selectedIssueId?: string;
  notInCatalog?: boolean;
  onSelect: (candidate: CorpusCandidateOption) => void;
}

export function CandidatePicker({
  candidates,
  selectedIssueId,
  notInCatalog,
  onSelect,
}: CandidatePickerProps) {
  if (notInCatalog && candidates.length === 0) {
    return (
      <div
        role="status"
        data-testid="not-in-catalog-badge"
        className="rounded-lg border border-amber-500/40 bg-amber-950/30 px-3 py-2 text-xs text-amber-200"
      >
        Not in catalog — showing observed fields only. You can edit details manually.
      </div>
    );
  }
  if (candidates.length === 0) return null;

  return (
    <div
      role="region"
      aria-label="Choose matching catalog candidate"
      className="space-y-2 rounded-lg border border-slate-700 bg-slate-900/60 p-3"
    >
      <div className="flex items-center justify-between">
        <p className="text-xs font-semibold uppercase tracking-wide text-slate-300">
          Catalog candidates
        </p>
        {notInCatalog && (
          <span
            data-testid="not-in-catalog-badge"
            className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] font-medium text-amber-200"
          >
            Not in catalog
          </span>
        )}
      </div>
      <ul className="space-y-1.5">
        {candidates.map((cand) => {
          const active = cand.issue_id === selectedIssueId;
          return (
            <li key={cand.issue_id}>
              <button
                type="button"
                aria-pressed={active}
                onClick={() => onSelect(cand)}
                className={`w-full rounded-md border px-3 py-2 text-left text-xs transition ${
                  active
                    ? "border-amber-400 bg-amber-500/15 text-amber-100"
                    : "border-slate-700 bg-slate-950/40 text-slate-200 hover:border-slate-500"
                }`}
              >
                <div className="font-medium">{cand.title}</div>
                {cand.distinguishing_features && (
                  <div className="mt-0.5 text-[11px] text-slate-400">
                    {cand.distinguishing_features}
                  </div>
                )}
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}
