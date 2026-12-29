export interface OfflinePackInfo {
  pack_id: string;
  title: string;
  category: string;
  version: string;
  bytes: number;
  installed: boolean;
}

interface OfflineCorpusStatusCardProps {
  version: string | null;
  lastSyncedAt: string | null;
  errorMessage?: string | null;
  packs: OfflinePackInfo[];
  onRetry: () => void;
  onTogglePack: (packId: string, install: boolean) => void;
}

export function OfflineCorpusStatusCard({
  version,
  lastSyncedAt,
  errorMessage,
  packs,
  onRetry,
  onTogglePack,
}: OfflineCorpusStatusCardProps) {
  return (
    <section
      aria-label="Offline reference corpus"
      className="space-y-3 rounded-xl border border-slate-700 bg-slate-900/60 p-4"
    >
      <div className="flex items-center justify-between gap-2">
        <div>
          <h3 className="text-sm font-semibold text-slate-100">Offline Reference Corpus</h3>
          <p className="text-xs text-slate-400">
            Version: {version ?? "Not synced"}
            {lastSyncedAt ? ` · Last sync: ${lastSyncedAt}` : ""}
          </p>
        </div>
        <button
          type="button"
          onClick={onRetry}
          className="rounded-md border border-slate-600 px-3 py-1 text-xs font-medium text-slate-200 hover:border-amber-400"
        >
          Sync now
        </button>
      </div>
      {errorMessage && (
        <div
          role="alert"
          data-testid="corpus-sync-error"
          className="rounded-md border border-red-500/40 bg-red-950/30 px-3 py-2 text-xs text-red-200"
        >
          {errorMessage}
        </div>
      )}
      {packs.length > 0 && (
        <ul className="space-y-2">
          {packs.map((pack) => (
            <li
              key={pack.pack_id}
              className="flex items-center justify-between rounded-md border border-slate-700/80 px-3 py-2 text-xs"
            >
              <div>
                <div className="font-medium text-slate-100">{pack.title}</div>
                <div className="text-[11px] text-slate-400">
                  {pack.category} · v{pack.version} · {Math.max(1, Math.round(pack.bytes / 1024))} KB
                </div>
              </div>
              <button
                type="button"
                onClick={() => onTogglePack(pack.pack_id, !pack.installed)}
                className="rounded border border-slate-600 px-2.5 py-1 text-[11px] text-slate-200 hover:border-amber-400"
              >
                {pack.installed ? "Remove" : "Install"}
              </button>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}
