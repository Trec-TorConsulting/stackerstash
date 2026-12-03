/**
 * Dealer cost cipher (mirror of `backend/apps/pos/cipher.py`).
 * `BLACKHORSE` -> B=1 L=2 A=3 C=4 K=5 H=6 O=7 R=8 S=9 E=0, so `$145.00` encodes as `BCK`;
 * cents are appended after a `.` only when non-zero (`$145.25` -> `BCK.LK`).
 */
import { centsToString, parseCents } from "./posMoney";

export const CIPHER_LENGTH = 10;
export const DEFAULT_COST_CIPHER = "BLACKHORSE";
const DIGITS = "1234567890";

export function normalizeCipher(cipher: string): string {
  const key = (cipher ?? "").trim().toUpperCase();
  if (key.length !== CIPHER_LENGTH) throw new Error(`Cost cipher must be exactly ${CIPHER_LENGTH} letters.`);
  if (!/^[A-Z]+$/.test(key)) throw new Error("Cost cipher may only contain letters A-Z.");
  if (new Set(key).size !== CIPHER_LENGTH) throw new Error("Cost cipher letters must all be unique.");
  return key;
}

export function encodeCost(amount: string | number | null | undefined, cipher: string): string {
  if (amount === null || amount === undefined || amount === "") return "";
  const key = normalizeCipher(cipher);
  const cents = parseCents(amount);
  if (cents < 0) throw new Error("Cost must be >= 0.");
  const map = (digits: string) => Array.from(digits, (d) => key[DIGITS.indexOf(d)]).join("");
  const [whole, frac] = centsToString(cents).split(".");
  return frac === "00" ? map(whole) : `${map(whole)}.${map(frac)}`;
}

export function decodeCost(code: string, cipher: string): string {
  const key = normalizeCipher(cipher);
  const [whole, frac] = (code ?? "").trim().toUpperCase().split(".");
  const unmap = (letters: string) =>
    Array.from(letters, (ch) => {
      const i = key.indexOf(ch);
      if (i < 0) throw new Error("Code contains letters outside the cipher.");
      return DIGITS[i];
    }).join("");
  const digits = unmap(whole);
  const cents = frac === undefined ? "00" : unmap(frac);
  if (!digits || cents.length !== 2) throw new Error("Malformed cost code.");
  return `${digits}.${cents}`;
}
