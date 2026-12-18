/** Retry with exponential backoff + jitter for idempotent uploads. */

export interface RetryOptions {
  retries?: number;
  baseDelayMs?: number;
  maxDelayMs?: number;
  /** Injectable for tests. */
  sleep?: (ms: number) => Promise<void>;
  random?: () => number;
  isOnline?: () => boolean;
}

/** True for failures worth retrying: network drops, timeouts, 408/425/429 and 5xx. */
export function isTransientUploadError(err: unknown): boolean {
  const status = (err as { status?: number } | null)?.status;
  if (typeof status === "number") {
    return status === 408 || status === 425 || status === 429 || status >= 500;
  }
  // fetch() rejects with TypeError on network failure; AbortError covers our timeout.
  if (err instanceof TypeError) return true;
  const name = (err as { name?: string } | null)?.name;
  return name === "AbortError" || name === "TimeoutError";
}

export function newIdempotencyKey(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID();
  }
  return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2, 12)}`;
}

export async function withUploadRetry<T>(
  attempt: (n: number) => Promise<T>,
  opts: RetryOptions = {},
): Promise<T> {
  const {
    retries = 3,
    baseDelayMs = 800,
    maxDelayMs = 8000,
    sleep = (ms) => new Promise<void>((r) => setTimeout(r, ms)),
    random = Math.random,
  } = opts;
  let lastErr: unknown;
  for (let n = 0; n <= retries; n += 1) {
    try {
      return await attempt(n);
    } catch (err) {
      lastErr = err;
      if (n === retries || !isTransientUploadError(err)) throw err;
      const exp = Math.min(maxDelayMs, baseDelayMs * 2 ** n);
      await sleep(Math.round(exp / 2 + random() * (exp / 2)));
    }
  }
  throw lastErr;
}
