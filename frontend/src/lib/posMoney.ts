/** Integer-cent money helpers shared by the POS modules (mirrors the backend's Decimal half-up rounding). */

export function parseCents(value: string | number | null | undefined): number {
  const text = String(value ?? "").trim();
  const m = /^(-?)(\d*)(?:\.(\d*))?$/.exec(text);
  if (!m || (m[2] === "" && (m[3] ?? "") === "")) {
    throw new Error("Invalid money amount.");
  }
  const frac = (m[3] ?? "").padEnd(3, "0");
  let cents = Number(m[2] || "0") * 100 + Number(frac.slice(0, 2));
  if (Number(frac[2]) >= 5) cents += 1; // half-up on the third decimal digit
  return m[1] === "-" ? -cents : cents;
}

export function centsToString(cents: number): string {
  const sign = cents < 0 ? "-" : "";
  const abs = Math.abs(Math.trunc(cents));
  return `${sign}${Math.floor(abs / 100)}.${String(abs % 100).padStart(2, "0")}`;
}

/** `$1,234.50` (en-US grouping, independent of the browser locale; mirrors the ZPL/PDF renderers). */
export function formatUsd(value: string | number | null | undefined): string {
  if (value === null || value === undefined || value === "") return "";
  const text = centsToString(parseCents(value));
  const neg = text.startsWith("-");
  const [whole, frac] = text.replace("-", "").split(".");
  return `${neg ? "-" : ""}$${whole.replace(/\B(?=(\d{3})+(?!\d))/g, ",")}.${frac}`;
}

/** `round-half-up(n / d)` for non-negative integers. */
export function divRoundHalfUp(n: number, d: number): number {
  return Math.floor((2 * n + d) / (2 * d));
}

/** Parse a decimal string to an integer scaled by 10^scale (half-up), e.g. `8.25` -> 82500 at scale 4. */
export function parseScaled(value: string | number, scale: number): number {
  const text = String(value).trim();
  const m = /^(\d*)(?:\.(\d*))?$/.exec(text);
  if (!m || (m[1] === "" && (m[2] ?? "") === "")) throw new Error("Invalid number.");
  const frac = (m[2] ?? "").padEnd(scale + 1, "0");
  let n = Number(m[1] || "0") * 10 ** scale + Number(frac.slice(0, scale) || "0");
  if (Number(frac[scale]) >= 5) n += 1;
  return n;
}
