import { Copy, MoreHorizontal, Receipt, TrendingUp } from "lucide-react";
import { useEffect, useRef, useState } from "react";

interface ItemMoreActionsMenuProps {
  isOnline: boolean;
  isDuplicating: boolean;
  showSaleAndQuotes: boolean;
  onDuplicate: () => void;
  onOpenQuotes: () => void;
  onOpenSale: () => void;
}

/**
 * Overflow action menu for secondary Item Detail operations (Duplicate, Get 3 Quotes, Record Sale)
 * so primary actions (Appraise Now, Delete) stay uncluttered.
 */
export function ItemMoreActionsMenu({
  isOnline,
  isDuplicating,
  showSaleAndQuotes,
  onDuplicate,
  onOpenQuotes,
  onOpenSale,
}: ItemMoreActionsMenuProps) {
  const [open, setOpen] = useState(false);
  const containerRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") setOpen(false);
    };
    const onPointerDown = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    window.addEventListener("keydown", onKeyDown);
    window.addEventListener("mousedown", onPointerDown);
    return () => {
      window.removeEventListener("keydown", onKeyDown);
      window.removeEventListener("mousedown", onPointerDown);
    };
  }, [open]);

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        aria-label="More actions"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
        className="inline-flex items-center gap-1.5 px-3 py-2 rounded-xl bg-slate-900 border border-slate-800 hover:border-amber-500/40 text-slate-200 text-sm font-medium transition min-h-[40px]"
      >
        <MoreHorizontal className="h-4 w-4" />
        <span className="hidden sm:inline">More</span>
      </button>

      {open && (
        <div
          role="menu"
          aria-label="Item secondary actions"
          className="absolute right-0 mt-2 w-52 rounded-xl border border-slate-800 bg-slate-900 shadow-2xl py-1.5 z-30"
        >
          <button
            type="button"
            role="menuitem"
            disabled={!isOnline || isDuplicating}
            onClick={() => {
              setOpen(false);
              onDuplicate();
            }}
            className="w-full flex items-center gap-2.5 px-3.5 py-2 text-left text-sm text-slate-200 hover:bg-slate-800/80 disabled:opacity-50 transition"
          >
            <Copy className="h-4 w-4 text-slate-400" />
            <span>{isDuplicating ? "Duplicating..." : "Duplicate Item"}</span>
          </button>

          {showSaleAndQuotes && (
            <>
              <button
                type="button"
                role="menuitem"
                disabled={!isOnline}
                onClick={() => {
                  setOpen(false);
                  onOpenQuotes();
                }}
                title={!isOnline ? "Unavailable while offline" : "Get buyback/consignment quotes"}
                className="w-full flex items-center gap-2.5 px-3.5 py-2 text-left text-sm text-slate-200 hover:bg-slate-800/80 disabled:opacity-50 transition"
              >
                <TrendingUp className="h-4 w-4 text-emerald-400" />
                <span>Get 3 Quotes</span>
              </button>

              <button
                type="button"
                role="menuitem"
                disabled={!isOnline}
                onClick={() => {
                  setOpen(false);
                  onOpenSale();
                }}
                title={!isOnline ? "Unavailable while offline" : "Record a full or partial sale"}
                className="w-full flex items-center gap-2.5 px-3.5 py-2 text-left text-sm text-slate-200 hover:bg-slate-800/80 disabled:opacity-50 transition"
              >
                <Receipt className="h-4 w-4 text-amber-400" />
                <span>Record Sale</span>
              </button>
            </>
          )}
        </div>
      )}
    </div>
  );
}
