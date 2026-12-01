import "@testing-library/jest-dom/vitest";

const makeStorage = () => {
  const store: Record<string, string> = {};
  return {
    getItem: (k: string) => store[k] ?? null,
    setItem: (k: string, v: string) => {
      store[k] = String(v);
    },
    removeItem: (k: string) => {
      delete store[k];
    },
    clear: () => {
      Object.keys(store).forEach((k) => delete store[k]);
    },
  };
};

Object.defineProperty(globalThis, "localStorage", {
  value: makeStorage(),
  configurable: true,
});
Object.defineProperty(globalThis, "sessionStorage", {
  value: makeStorage(),
  configurable: true,
});
