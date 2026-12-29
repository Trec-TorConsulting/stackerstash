import { useState } from "react";

export interface KnowledgeSearchItem {
  issue_id: string;
  title: string;
  asset_class: string;
  year?: number | null;
}

interface Props {
  items: KnowledgeSearchItem[];
  offline?: boolean;
  onSearch: (query: string) => void;
  onSelectIssue: (issueId: string) => void;
  onReportError?: (issueId: string, description: string) => void;
}

export function KnowledgeBrowserPanel({
  items,
  offline,
  onSearch,
  onSelectIssue,
  onReportError,
}: Props) {
  const [query, setQuery] = useState("");
  const [reportText, setReportText] = useState("");

  return (
    <section aria-label="Knowledge browser" className="space-y-3 rounded-xl border border-slate-700 bg-slate-900/60 p-4">
      <div className="flex items-center justify-between">
        <h2 className="text-sm font-semibold text-slate-100">Knowledge Base</h2>
        {offline && (
          <span data-testid="kb-offline-badge" className="rounded bg-amber-500/20 px-2 py-0.5 text-[11px] text-amber-200">
            Offline
          </span>
        )}
      </div>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          onSearch(query);
        }}
        className="flex gap-2"
      >
        <input
          type="search"
          aria-label="Search knowledge base"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder="Search coins, banknotes, varieties..."
          className="flex-1 rounded-md border border-slate-700 bg-slate-950 px-3 py-1.5 text-xs text-slate-100"
        />
        <button type="submit" className="rounded-md border border-slate-600 px-3 py-1.5 text-xs text-slate-200">
          Search
        </button>
      </form>
      {items.length === 0 ? (
        <div className="text-xs text-slate-400">
          No results.{" "}
          <button type="button" className="underline" onClick={() => { setQuery(""); onSearch(""); }}>
            Clear filters
          </button>
        </div>
      ) : (
        <ul className="space-y-1.5">
          {items.map((item) => (
            <li key={item.issue_id} className="flex items-center justify-between rounded border border-slate-800 px-3 py-2 text-xs">
              <button type="button" onClick={() => onSelectIssue(item.issue_id)} className="text-left font-medium text-slate-100 hover:underline">
                {item.title}
              </button>
              <span className="text-[11px] text-slate-400">{item.asset_class}</span>
            </li>
          ))}
        </ul>
      )}
      {onReportError && items[0] && (
        <div className="flex gap-2 pt-2">
          <input
            type="text"
            aria-label="Report correction"
            value={reportText}
            onChange={(e) => setReportText(e.target.value)}
            placeholder="Report an error..."
            className="flex-1 rounded border border-slate-700 bg-slate-950 px-2.5 py-1 text-xs text-slate-100"
          />
          <button
            type="button"
            onClick={() => {
              if (reportText.trim()) {
                onReportError(items[0].issue_id, reportText.trim());
                setReportText("");
              }
            }}
            className="rounded border border-amber-500/50 px-2.5 py-1 text-xs text-amber-200"
          >
            Report
          </button>
        </div>
      )}
    </section>
  );
}
