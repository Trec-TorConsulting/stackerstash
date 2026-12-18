import { Sparkles, X } from "lucide-react";
import { useEffect, useState } from "react";
import {
  dismissWhatsNew,
  isWhatsNewDismissed,
  WHATS_NEW_ENTRIES,
  WHATS_NEW_VERSION,
} from "../content/whatsNew";

interface WhatsNewDialogProps {
  version?: string;
}

export function WhatsNewDialog({ version = WHATS_NEW_VERSION }: WhatsNewDialogProps) {
  const [open, setOpen] = useState(() => !isWhatsNewDismissed(version));

  useEffect(() => {
    if (!open) return;
    // Mark as seen as soon as it is shown once for this release so reloads don't re-open it.
    dismissWhatsNew(version);
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, version]);

  if (!open) return null;

  function handleDismiss() {
    dismissWhatsNew(version);
    setOpen(false);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-labelledby="whats-new-title"
      onClick={(e) => {
        if (e.target === e.currentTarget) handleDismiss();
      }}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/75 p-4 backdrop-blur-xs"
    >
      <div className="w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-800 p-6 shadow-2xl space-y-4">
        <div className="flex items-start justify-between gap-3">
          <div className="flex items-center gap-2.5">
            <Sparkles className="h-5 w-5 text-amber-400 shrink-0" />
            <div>
              <h2 id="whats-new-title" className="text-base font-bold text-slate-100">
                What&apos;s New in Stacker Stash
              </h2>
              <p className="text-xs text-slate-400">Release {version}</p>
            </div>
          </div>
          <button
            type="button"
            onClick={handleDismiss}
            aria-label="Close What's New"
            className="p-1.5 rounded-lg text-slate-400 hover:text-slate-100 hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <ul className="space-y-3">
          {WHATS_NEW_ENTRIES.map((entry) => (
            <li
              key={entry.title}
              className="p-3 rounded-xl bg-slate-950 border border-slate-800/80"
            >
              <p className="text-xs font-semibold text-amber-300">{entry.title}</p>
              <p className="text-xs text-slate-300 mt-0.5 leading-relaxed">{entry.description}</p>
            </li>
          ))}
        </ul>

        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={handleDismiss}
            className="px-4 py-2 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold text-xs"
          >
            Got it
          </button>
        </div>
      </div>
    </div>
  );
}
