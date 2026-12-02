import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from "react";

export type ToastTone = "success" | "error" | "info";

export interface ToastItem {
  id: number;
  message: string;
  tone: ToastTone;
}

interface ToastContextValue {
  pushToast: (message: string, tone?: ToastTone) => void;
  success: (message: string) => void;
  error: (message: string) => void;
  info: (message: string) => void;
  dismissToast: (id: number) => void;
}

const NOOP_TOAST: ToastContextValue = {
  pushToast: () => {},
  success: () => {},
  error: () => {},
  info: () => {},
  dismissToast: () => {},
};

const ToastContext = createContext<ToastContextValue>(NOOP_TOAST);

export function ToastProvider({ children }: { children: ReactNode }) {
  const [toasts, setToasts] = useState<ToastItem[]>([]);
  const [paused, setPaused] = useState(false);
  const nextIdRef = useRef(1);
  const timersRef = useRef<Map<number, number>>(new Map());

  const dismissToast = useCallback((id: number) => {
    const timer = timersRef.current.get(id);
    if (timer !== undefined) {
      window.clearTimeout(timer);
      timersRef.current.delete(id);
    }
    setToasts((prev) => prev.filter((t) => t.id !== id));
  }, []);

  const scheduleAutoDismiss = useCallback((id: number) => {
    if (timersRef.current.has(id)) {
      window.clearTimeout(timersRef.current.get(id));
    }
    const timer = window.setTimeout(() => {
      timersRef.current.delete(id);
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 4500);
    timersRef.current.set(id, timer);
  }, []);

  const pushToast = useCallback(
    (message: string, tone: ToastTone = "info") => {
      if (!message) return;
      const id = nextIdRef.current++;
      setToasts((prev) => {
        const dropped = prev.slice(0, Math.max(0, prev.length - 3));
        for (const d of dropped) {
          const dt = timersRef.current.get(d.id);
          if (dt !== undefined) {
            window.clearTimeout(dt);
            timersRef.current.delete(d.id);
          }
        }
        return [...prev.slice(-3), { id, message, tone }];
      });
      if (!paused) {
        scheduleAutoDismiss(id);
      }
    },
    [paused, scheduleAutoDismiss]
  );

  useEffect(() => {
    const timers = timersRef.current;
    if (paused) {
      timers.forEach((timer) => window.clearTimeout(timer));
      timers.clear();
      return;
    }
    for (const t of toasts) {
      if (!timers.has(t.id)) {
        scheduleAutoDismiss(t.id);
      }
    }
  }, [paused, toasts, scheduleAutoDismiss]);

  useEffect(() => {
    const timers = timersRef.current;
    return () => {
      timers.forEach((timer) => window.clearTimeout(timer));
      timers.clear();
    };
  }, []);

  const value = useMemo<ToastContextValue>(
    () => ({
      pushToast,
      success: (msg: string) => pushToast(msg, "success"),
      error: (msg: string) => pushToast(msg, "error"),
      info: (msg: string) => pushToast(msg, "info"),
      dismissToast,
    }),
    [pushToast, dismissToast]
  );

  const politeToasts = toasts.filter((t) => t.tone !== "error");
  const assertiveToasts = toasts.filter((t) => t.tone === "error");

  return (
    <ToastContext.Provider value={value}>
      {children}
      <div
        onMouseEnter={() => setPaused(true)}
        onMouseLeave={() => setPaused(false)}
        onFocus={() => setPaused(true)}
        onBlur={() => setPaused(false)}
        className="fixed bottom-[calc(4.75rem+env(safe-area-inset-bottom,0px))] md:bottom-4 right-4 z-50 flex flex-col gap-2 max-w-sm w-[calc(100vw-2rem)] pointer-events-none"
      >
        <div aria-live="polite" aria-atomic="false" className="flex flex-col gap-2">
          {politeToasts.map((t) => (
            <div
              key={t.id}
              role="status"
              className={`pointer-events-auto flex items-start gap-2.5 px-3.5 py-2.5 rounded-xl border shadow-lg text-xs backdrop-blur ${
                t.tone === "success"
                  ? "bg-emerald-950/95 border-emerald-500/40 text-emerald-200"
                  : "bg-slate-900/95 border-slate-700 text-slate-200"
              }`}
            >
              {t.tone === "success" ? (
                <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0 mt-0.5" />
              ) : (
                <Info className="h-4 w-4 text-amber-400 shrink-0 mt-0.5" />
              )}
              <span className="flex-1 leading-relaxed">{t.message}</span>
              <button
                type="button"
                onClick={() => dismissToast(t.id)}
                aria-label="Dismiss notification"
                className="text-slate-400 hover:text-slate-100 shrink-0 min-h-[28px] min-w-[28px] flex items-center justify-center"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
        <div aria-live="assertive" aria-atomic="false" className="flex flex-col gap-2">
          {assertiveToasts.map((t) => (
            <div
              key={t.id}
              role="alert"
              className="pointer-events-auto flex items-start gap-2.5 px-3.5 py-2.5 rounded-xl border shadow-lg text-xs backdrop-blur bg-rose-950/95 border-rose-500/40 text-rose-200"
            >
              <AlertCircle className="h-4 w-4 text-rose-400 shrink-0 mt-0.5" />
              <span className="flex-1 leading-relaxed">{t.message}</span>
              <button
                type="button"
                onClick={() => dismissToast(t.id)}
                aria-label="Dismiss notification"
                className="text-slate-400 hover:text-slate-100 shrink-0 min-h-[28px] min-w-[28px] flex items-center justify-center"
              >
                <X className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>
      </div>
    </ToastContext.Provider>
  );
}

export function useToast(): ToastContextValue {
  return useContext(ToastContext);
}
