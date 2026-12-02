/**
 * URL and redirect safety helpers to prevent XSS (`javascript:`, `data:`),
 * phishing redirects, and backslash/cross-origin open redirects.
 */

export interface SanitizeUrlOptions {
  /**
   * Optional list of allowed hostnames (e.g. `["checkout.stripe.com", "billing.stripe.com"]`).
   * Subdomains of listed hosts are also permitted. When provided, `https:` is strictly required.
   */
  allowedHosts?: readonly string[];
  /**
   * Whether `http:` is permitted when `allowedHosts` is not specified. Defaults to `true`.
   */
  allowHttp?: boolean;
}

/**
 * Validates and normalizes an external URL. Returns `null` if the URL is empty,
 * malformed, uses a disallowed protocol (`javascript:`, `data:`, etc.), or fails
 * the optional hostname allowlist.
 */
export function sanitizeExternalUrl(
  raw: string | null | undefined,
  allowedHostsOrOptions?: readonly string[] | SanitizeUrlOptions,
): string | null {
  if (!raw || typeof raw !== "string") {
    return null;
  }
  const trimmed = raw.trim();
  if (!trimmed) {
    return null;
  }
  // Reject ASCII control characters or backslashes that browsers may normalize unexpectedly
  if (/[\x00-\x1f\x7f\\]/.test(trimmed)) {
    return null;
  }

  let parsed: URL;
  try {
    parsed = new URL(trimmed);
  } catch {
    return null;
  }

  const options: SanitizeUrlOptions = Array.isArray(allowedHostsOrOptions)
    ? { allowedHosts: allowedHostsOrOptions }
    : ((allowedHostsOrOptions as SanitizeUrlOptions | undefined) ?? {});

  const allowedHosts = options.allowedHosts;
  const hasAllowlist = Boolean(allowedHosts && allowedHosts.length > 0);
  const allowHttp = hasAllowlist ? false : (options.allowHttp ?? true);

  const protocol = parsed.protocol.toLowerCase();
  if (protocol !== "https:" && !(allowHttp && protocol === "http:")) {
    return null;
  }

  if (hasAllowlist && allowedHosts) {
    const hostname = parsed.hostname.toLowerCase();
    const matched = allowedHosts.some((entry) => {
      const normalized = entry.trim().toLowerCase();
      if (!normalized) return false;
      return hostname === normalized || hostname.endsWith(`.${normalized}`);
    });
    if (!matched) {
      return null;
    }
  }

  if (parsed.pathname === "/" && !parsed.search && !parsed.hash && !trimmed.endsWith("/")) {
    return parsed.origin;
  }
  return parsed.toString();
}

/**
 * Validates an internal `next` redirect path, rejecting open redirects
 * (`//evil.com`, `/\evil.com`, `https://evil.com`), control characters, and
 * `/login` or `/register` redirect loops.
 */
export function getSafeNextPath(rawNext: string | null | undefined): string | null {
  if (!rawNext || typeof rawNext !== "string") {
    return null;
  }
  const trimmed = rawNext.trim();
  if (!trimmed || !trimmed.startsWith("/") || trimmed.startsWith("//")) {
    return null;
  }
  if (/[\x00-\x1f\x7f\\]/.test(trimmed)) {
    return null;
  }

  const origin =
    typeof window !== "undefined" && window.location?.origin
      ? window.location.origin
      : "https://stackerstash.com";

  let parsed: URL;
  try {
    parsed = new URL(trimmed, origin);
  } catch {
    return null;
  }

  if (parsed.origin !== origin) {
    return null;
  }

  if (parsed.pathname === "/login" || parsed.pathname === "/register") {
    return null;
  }

  return `${parsed.pathname}${parsed.search}${parsed.hash}`;
}
