import { CheckCircle2, Download, MoreVertical, PlusSquare, Share, Smartphone, X } from "lucide-react";
import type { PwaInstallPlatform } from "../hooks/usePwaInstall";
import { Modal } from "./Modal";

interface PwaInstallModalProps {
  open: boolean;
  onClose: () => void;
  platform: PwaInstallPlatform;
  canInstall: boolean;
  installed: boolean;
  onPromptInstall: () => Promise<boolean> | void;
}

export function PwaInstallModal({
  open,
  onClose,
  platform,
  canInstall,
  installed,
  onPromptInstall,
}: PwaInstallModalProps) {
  return (
    <Modal open={open} onClose={onClose} ariaLabel="Install Stacker Stash App">
      <div className="space-y-4 text-sm text-slate-300">
        <div className="flex items-center justify-between gap-2">
          <h2 className="text-base font-bold text-slate-100">Install Stacker Stash App</h2>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close install dialog"
            className="flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 hover:bg-slate-800 hover:text-slate-200 transition"
          >
            <X className="h-4 w-4" />
          </button>
        </div>
        {installed ? (
          <div className="flex items-start gap-3 rounded-xl border border-emerald-500/30 bg-emerald-500/10 p-3.5 text-emerald-200">
            <CheckCircle2 className="h-5 w-5 shrink-0 text-emerald-400 mt-0.5" />
            <div>
              <p className="font-semibold">Already installed</p>
              <p className="text-xs text-emerald-200/80 mt-0.5">
                You are currently running Stacker Stash in standalone app mode.
              </p>
            </div>
          </div>
        ) : canInstall ? (
          <div className="space-y-3">
            <p className="text-slate-300">
              Install Stacker Stash on your device for instant launch, full-screen layout, and offline
              vault access.
            </p>
            <button
              type="button"
              onClick={async () => {
                await onPromptInstall();
                onClose();
              }}
              className="w-full inline-flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-amber-500 hover:bg-amber-400 text-slate-950 font-semibold transition"
            >
              <Download className="h-4 w-4" />
              Install Stacker Stash
            </button>
          </div>
        ) : platform === "ios" ? (
          <div className="space-y-3">
            <p className="text-slate-300">
              Install Stacker Stash on your iPhone or iPad for a native full-screen experience and
              offline access:
            </p>
            <ol className="space-y-2.5 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
              <li className="flex items-start gap-2.5">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-500/20 text-amber-300 font-bold">
                  1
                </span>
                <span>
                  Tap the <strong className="text-slate-100 inline-flex items-center gap-1">Share <Share className="h-3.5 w-3.5 inline text-amber-300" /></strong> button in Safari&apos;s toolbar.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-500/20 text-amber-300 font-bold">
                  2
                </span>
                <span>
                  Scroll down and tap <strong className="text-slate-100 inline-flex items-center gap-1">Add to Home Screen <PlusSquare className="h-3.5 w-3.5 inline text-amber-300" /></strong>.
                </span>
              </li>
              <li className="flex items-start gap-2.5">
                <span className="flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-amber-500/20 text-amber-300 font-bold">
                  3
                </span>
                <span>
                  Tap <strong className="text-slate-100">Add</strong> in the top-right corner, then open
                  Stacker Stash from your Home Screen.
                </span>
              </li>
            </ol>
          </div>
        ) : platform === "macos-safari" ? (
          <div className="space-y-3">
            <p className="text-slate-300">
              Install Stacker Stash as a standalone Mac app from Safari:
            </p>
            <ol className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
              <li>
                1. Click <strong className="text-slate-100">File → Add to Dock</strong> in the Safari menu
                bar (or click the <strong className="text-slate-100">Share</strong> button and choose{" "}
                <strong className="text-slate-100">Add to Dock</strong>).
              </li>
              <li>
                2. Click <strong className="text-slate-100">Add</strong> to pin Stacker Stash to your Dock.
              </li>
            </ol>
          </div>
        ) : (
          <div className="space-y-3">
            <div className="flex items-start gap-2.5 text-slate-300">
              <Smartphone className="h-5 w-5 shrink-0 text-amber-400 mt-0.5" />
              <p>
                Install Stacker Stash directly from your browser for a standalone window and offline
                vault caching:
              </p>
            </div>
            <ol className="space-y-2 rounded-xl border border-slate-800 bg-slate-950/70 p-3.5 text-xs">
              <li className="flex items-start gap-2">
                <span className="font-bold text-amber-300">1.</span>
                <span>
                  In Chrome or Edge, click the <strong className="text-slate-100">Install</strong> icon in
                  the right side of the address bar, or open the browser menu{" "}
                  <MoreVertical className="h-3.5 w-3.5 inline text-slate-400" /> →{" "}
                  <strong className="text-slate-100">Cast, save, and share → Install page as app</strong>.
                </span>
              </li>
              <li className="flex items-start gap-2">
                <span className="font-bold text-amber-300">2.</span>
                <span>
                  On Android Chrome, tap <strong className="text-slate-100">⋮ → Add to Home screen</strong>{" "}
                  or <strong className="text-slate-100">Install app</strong>.
                </span>
              </li>
            </ol>
          </div>
        )}

        <div className="flex justify-end pt-1">
          <button
            type="button"
            onClick={onClose}
            className="px-4 py-2 rounded-xl border border-slate-700 hover:bg-slate-800 text-xs font-medium text-slate-200 transition"
          >
            Close
          </button>
        </div>
      </div>
    </Modal>
  );
}
