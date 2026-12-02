import * as Sentry from '@sentry/react-native';

let initialized = false;

/**
 * Initialise Sentry crash reporting. Safe to call multiple times; it is a no-op
 * when `EXPO_PUBLIC_SENTRY_DSN` is not configured (local dev / CI / tests).
 */
export function initSentry(): boolean {
  if (initialized) return true;
  const dsn = process.env.EXPO_PUBLIC_SENTRY_DSN;
  if (!dsn) return false;
  try {
    Sentry.init({
      dsn,
      sendDefaultPii: false,
      tracesSampleRate: 0.1,
      enabled: typeof __DEV__ === 'undefined' ? true : !__DEV__,
    });
    initialized = true;
  } catch (err) {
    console.warn('Sentry init failed:', err);
  }
  return initialized;
}

export function captureException(error: unknown, context?: Record<string, unknown>): void {
  try {
    Sentry.captureException(error, context ? { extra: context } : undefined);
  } catch {
    // Never let crash reporting throw.
  }
}
