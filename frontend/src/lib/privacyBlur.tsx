import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useState,
  type ReactNode,
} from "react";

/** localStorage key for the one-tap Coin-Show Privacy Blur preference. */
export const PRIVACY_BLUR_KEY = "stackerstash.privacyBlur";
export const PRIVACY_MASK = "••••••";
export const PRIVACY_LOCATION_MASK = "Hidden (Privacy Mode)";

export interface PrivacyBlurValue {
  /** True while financial totals and storage locations are masked. */
  enabled: boolean;
  toggle: () => void;
  setEnabled: (next: boolean) => void;
  /** Replace a formatted dollar / P&L string with the mask when blur is on. */
  maskMoney: (formatted: string) => string;
  /** Replace a physical storage location note with the hidden label when blur is on. */
  maskLocation: (text: string) => string;
}

function readStored(): boolean {
  try {
    return typeof localStorage !== "undefined" && localStorage.getItem(PRIVACY_BLUR_KEY) === "1";
  } catch {
    return false;
  }
}

function writeStored(value: boolean): void {
  try {
    if (typeof localStorage === "undefined") return;
    if (value) localStorage.setItem(PRIVACY_BLUR_KEY, "1");
    else localStorage.removeItem(PRIVACY_BLUR_KEY);
  } catch {
    // storage may be unavailable (private mode); the in-memory state still works
  }
}

function buildValue(
  enabled: boolean,
  setEnabled: (next: boolean) => void,
  toggle: () => void,
): PrivacyBlurValue {
  return {
    enabled,
    toggle,
    setEnabled,
    maskMoney: (formatted) => (enabled ? PRIVACY_MASK : formatted),
    maskLocation: (text) => (enabled ? PRIVACY_LOCATION_MASK : text),
  };
}

// Without a provider (e.g. isolated page tests, public pages) nothing is masked.
const PrivacyBlurContext = createContext<PrivacyBlurValue>(
  buildValue(false, () => {}, () => {}),
);

export function PrivacyBlurProvider({ children }: { children: ReactNode }) {
  const [enabled, setEnabledState] = useState<boolean>(() => readStored());

  const setEnabled = useCallback((next: boolean) => {
    setEnabledState(next);
    writeStored(next);
  }, []);

  const toggle = useCallback(() => {
    setEnabledState((prev) => {
      const next = !prev;
      writeStored(next);
      return next;
    });
  }, []);

  useEffect(() => {
    function onStorage(e: StorageEvent) {
      if (e.key === PRIVACY_BLUR_KEY) setEnabledState(e.newValue === "1");
    }
    function onKeyDown(e: KeyboardEvent) {
      // Alt+Shift+P toggles Privacy Blur from anywhere in the app.
      if (e.altKey && e.shiftKey && e.code === "KeyP") {
        e.preventDefault();
        toggle();
      }
    }
    window.addEventListener("storage", onStorage);
    window.addEventListener("keydown", onKeyDown);
    return () => {
      window.removeEventListener("storage", onStorage);
      window.removeEventListener("keydown", onKeyDown);
    };
  }, [toggle]);

  const value = useMemo(
    () => buildValue(enabled, setEnabled, toggle),
    [enabled, setEnabled, toggle],
  );

  return <PrivacyBlurContext.Provider value={value}>{children}</PrivacyBlurContext.Provider>;
}

export function usePrivacyBlur(): PrivacyBlurValue {
  return useContext(PrivacyBlurContext);
}
