import { Search, X } from "lucide-react";
import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type CollectionItem } from "../lib/api";

export interface PaletteDestination {
  to: string;
  label: string;
  section?: string;
}

interface CommandPaletteProps {
  open: boolean;
  onClose: () => void;
  destinations: PaletteDestination[];
}

export function CommandPalette({ open, onClose, destinations }: CommandPaletteProps) {
  const navigate = useNavigate();
  const inputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<CollectionItem[]>([]);
  const [searching, setSearching] = useState(false);

  useEffect(() => {
    if (open) {
      setQuery("");
      setItems([]);
      setTimeout(() => inputRef.current?.focus(), 0);
    }
  }, [open]);

  useEffect(() => {
    if (!open) return;
    function onKeyDown(e: KeyboardEvent) {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
      }
    }
    window.addEventListener("keydown", onKeyDown);
    return () => window.removeEventListener("keydown", onKeyDown);
  }, [open, onClose]);

  useEffect(() => {
    if (!open) return;
    const trimmed = query.trim();
    if (trimmed.length < 2) {
      setItems([]);
      setSearching(false);
      return;
    }
    let cancelled = false;
    setSearching(true);
    const timer = setTimeout(() => {
      api
        .getItems({ q: trimmed })
        .then((res) => {
          if (!cancelled) setItems((res || []).slice(0, 6));
        })
        .catch(() => {
          if (!cancelled) setItems([]);
        })
        .finally(() => {
          if (!cancelled) setSearching(false);
        });
    }, 150);
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, [open, query]);

  const filteredDestinations = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return destinations;
    return destinations.filter(
      (d) =>
        d.label.toLowerCase().includes(q) ||
        d.to.toLowerCase().includes(q) ||
        (d.section || "").toLowerCase().includes(q)
    );
  }, [destinations, query]);

  if (!open) return null;

  function selectRoute(to: string) {
    onClose();
    navigate(to);
  }

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Command palette"
      className="fixed inset-0 z-50 flex items-start justify-center bg-slate-950/75 pt-20 px-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="w-full max-w-lg rounded-2xl bg-slate-900 border border-slate-800 shadow-2xl overflow-hidden"
        onClick={(e) => e.stopPropagation()}
      >
        <div className="flex items-center gap-2.5 px-4 py-3 border-b border-slate-800">
          <Search className="h-4 w-4 text-slate-400 shrink-0" />
          <input
            ref={inputRef}
            type="text"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Jump to a page or search active vault items..."
            aria-label="Search destinations and items"
            className="flex-1 bg-transparent text-sm text-slate-100 placeholder:text-slate-500 focus:outline-none"
          />
          <button
            type="button"
            onClick={onClose}
            aria-label="Close command palette"
            className="p-1 rounded-lg text-slate-400 hover:text-slate-100"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="max-h-80 overflow-y-auto p-2 space-y-2">
          <div>
            <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
              Destinations
            </p>
            {filteredDestinations.length === 0 ? (
              <p className="px-2 py-1.5 text-xs text-slate-500">No matching destinations.</p>
            ) : (
              filteredDestinations.map((dest) => (
                <button
                  key={dest.to}
                  type="button"
                  onClick={() => selectRoute(dest.to)}
                  className="w-full text-left px-3 py-2 rounded-xl hover:bg-slate-800 text-xs text-slate-200 flex items-center justify-between"
                >
                  <span className="font-medium">{dest.label}</span>
                  <span className="text-[11px] text-slate-500">{dest.to}</span>
                </button>
              ))
            )}
          </div>

          {query.trim().length >= 2 && (
            <div className="pt-1 border-t border-slate-800/80">
              <p className="px-2 py-1 text-[10px] font-semibold uppercase tracking-wider text-slate-500">
                Active Vault Items
              </p>
              {searching ? (
                <p className="px-2 py-1.5 text-xs text-slate-400">Searching vault...</p>
              ) : items.length === 0 ? (
                <p className="px-2 py-1.5 text-xs text-slate-500">No matching items in active vault.</p>
              ) : (
                items.map((item) => (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => selectRoute(`/items/${item.id}`)}
                    className="w-full text-left px-3 py-2 rounded-xl hover:bg-slate-800 text-xs text-slate-200 flex items-center justify-between gap-2"
                  >
                    <span className="truncate font-medium">{item.title}</span>
                    <span className="text-[11px] text-slate-500 shrink-0">{item.category}</span>
                  </button>
                ))
              )}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
