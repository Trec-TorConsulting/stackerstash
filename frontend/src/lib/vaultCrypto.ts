/** Client-side AES-256-GCM helpers for ZK vault fields (WebCrypto). */

function b64encode(buf: ArrayBuffer | Uint8Array): string {
  const bytes = buf instanceof Uint8Array ? buf : new Uint8Array(buf);
  let binary = "";
  bytes.forEach((b) => {
    binary += String.fromCharCode(b);
  });
  return btoa(binary);
}

function b64decode(b64: string): Uint8Array<ArrayBuffer> {
  const binary = atob(b64);
  const out = new Uint8Array(binary.length);
  for (let i = 0; i < binary.length; i++) out[i] = binary.charCodeAt(i);
  return out;
}

export async function generateDek(): Promise<CryptoKey> {
  return crypto.subtle.generateKey({ name: "AES-GCM", length: 256 }, true, ["encrypt", "decrypt"]);
}

export async function encryptField(key: CryptoKey, plaintext: string): Promise<string> {
  const iv = crypto.getRandomValues(new Uint8Array(12));
  const encoded = new TextEncoder().encode(plaintext);
  const cipher = await crypto.subtle.encrypt({ name: "AES-GCM", iv }, key, encoded);
  return `${b64encode(iv)}.${b64encode(cipher)}`;
}

export async function decryptField(key: CryptoKey, payload: string): Promise<string> {
  const [ivB64, cipherB64] = payload.split(".");
  if (!ivB64 || !cipherB64) throw new Error("Invalid ciphertext payload");
  const iv = b64decode(ivB64);
  const cipher = b64decode(cipherB64);
  const plain = await crypto.subtle.decrypt({ name: "AES-GCM", iv }, key, cipher);
  return new TextDecoder().decode(plain);
}

export async function exportRawKeyB64(key: CryptoKey): Promise<string> {
  const raw = await crypto.subtle.exportKey("raw", key);
  return b64encode(raw);
}

export async function importRawKeyB64(b64: string): Promise<CryptoKey> {
  return crypto.subtle.importKey("raw", b64decode(b64), { name: "AES-GCM" }, true, [
    "encrypt",
    "decrypt",
  ]);
}

/** Decoy PIN vault switcher: derive a separate key namespace marker. */
export function decoyVaultId(pin: string): string {
  return `decoy:${pin.length}:${pin.charCodeAt(0) || 0}`;
}
