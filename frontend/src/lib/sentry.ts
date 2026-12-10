import * as Sentry from "@sentry/react";

let initialized = false;

const SCRUBBED_HEADERS = new Set([
  "authorization",
  "cookie",
  "set-cookie",
  "x-api-key",
  "x-csrf-token",
]);

export function scrubSentryEvent<T extends Record<string, unknown>>(event: T): T {
  const req = event.request as
    | {
        headers?: Record<string, unknown>;
        cookies?: unknown;
        data?: unknown;
      }
    | undefined;
  if (req) {
    if (req.headers && typeof req.headers === "object") {
      const cleaned: Record<string, unknown> = {};
      for (const [key, val] of Object.entries(req.headers)) {
        if (!SCRUBBED_HEADERS.has(key.toLowerCase())) {
          cleaned[key] = val;
        }
      }
      req.headers = cleaned;
    }
    delete req.cookies;
    delete req.data;
  }
  return event;
}

export function initWebSentry(dsnOverride?: string): boolean {
  const dsn = (dsnOverride ?? (import.meta.env.VITE_SENTRY_DSN || "")).trim();
  if (!dsn) {
    initialized = false;
    return false;
  }
  Sentry.init({
    dsn,
    beforeSend(event) {
      return scrubSentryEvent(event as unknown as Record<string, unknown>) as unknown as typeof event;
    },
  });
  initialized = true;
  return true;
}

export function isWebSentryInitialized(): boolean {
  return initialized;
}

export function captureWebException(error: unknown, extra?: Record<string, unknown>): void {
  if (!initialized) return;
  Sentry.captureException(error, extra ? { extra } : undefined);
}

export function resetWebSentryForTest(): void {
  initialized = false;
}
