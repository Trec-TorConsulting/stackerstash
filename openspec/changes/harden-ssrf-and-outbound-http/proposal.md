# Proposal

## Why
The backend currently has critical Server-Side Request Forgery (SSRF) and outbound HTTP injection vulnerabilities across Ollama BYOK integration, remote CSV photo imports, and PCGS/PSA certification lookups:
1. `validate_ollama_url` (`backend/apps/accounts/models.py:268-341`) performs syntactic-only host checks without DNS resolution or IP pinning, omits trailing-dot normalization (`.rstrip(".")`), misses decimal/hex/octal/short IPv4 encodings and CGNAT (`100.64.0.0/10`), allows arbitrary ports/paths/queries/fragments (`?#` injection), and defaults `OLLAMA_ALLOWED_HOSTS` (`backend/config/settings.py:191-199`) to allowlist `localhost` and `127.0.0.1` even when `DEBUG=False`.
2. `_post_ollama_chat` (`backend/apps/vision/services.py:460-489`) uses unpinned `httpx.Client(timeout=timeout)` without `follow_redirects=False` or `trust_env=False`, buffers unbounded `resp.text`, and echoes raw socket/HTTP exceptions as a port-scanning oracle.
3. `_validate_public_http_url` and `_download_and_validate_photo` (`backend/apps/catalog/importer.py:556-644`) perform a pre-flight `socket.getaddrinfo` check followed by a separate `httpx.Client.stream` DNS lookup (vulnerable to TTL=0 DNS rebinding), and stream up to 10 MB before checking `Content-Type`.
4. `lookup_pcgs_cert`, `lookup_psa_cert` (`backend/apps/valuation/providers.py:89, 838`), and `build_cert_verification_url` (`backend/apps/catalog/reference_data/cert_patterns.py:32`) interpolate unvalidated `cert_number` values directly into URL paths, enabling path traversal (`../`) and query-string injection with bearer tokens attached.

## What Changes
- Introduce a shared DNS-pinned `httpx.HTTPTransport` module (`backend/config/safe_http.py`) that resolves all `A`/`AAAA` records via `socket.getaddrinfo`, unpacks `ip.ipv4_mapped`, rejects any non-global IP (`not ip.is_global`, blocking loopback, RFC1918, link-local, CGNAT `100.64.0.0/10`, ULA `fc00::/7`, multicast, reserved, and unspecified), and connects directly to the validated IP while preserving the `Host` header and TLS SNI.
- Harden `validate_ollama_url` (`backend/apps/accounts/models.py`) to strip trailing dots, reject non-empty paths/queries/fragments, restrict ports to an explicit allowlist (`80`, `443`, `11434` or operator-configured `OLLAMA_ALLOWED_PORTS`), and default `OLLAMA_ALLOWED_HOSTS` to empty (`""`) when `DEBUG=False`.
- Enforce the DNS-pinned transport, `follow_redirects=False`, `trust_env=False`, a `2 MB` streaming response cap, and opaque error reporting in `_post_ollama_chat` (`backend/apps/vision/services.py`).
- Enforce the DNS-pinned transport across every redirect hop (max 5), `Content-Type: image/*` (excluding `image/svg+xml`) pre-check, and Pillow `img.format` allowlist in `backend/apps/catalog/importer.py`.
- Validate `cert_number` against `^[A-Za-z0-9.-]{3,32}$` and percent-encode path segments with `urllib.parse.quote(cert, safe="")` in `lookup_pcgs_cert`, `lookup_psa_cert`, `build_cert_verification_url`, and Vision's `_normalize_candidate`.

## Capabilities
- `quality-and-security-assurance` [MODIFIED]: Strengthen SSRF protections for `OLLAMA_URL` and remote CSV photo imports with DNS-pinned HTTP transport, CGNAT/IPv6/trailing-dot/alt-IP blocking, response size caps, and strict `cert_number` URL path validation.

## Impact
- **Backend Modules:** `backend/config/safe_http.py` (new), `backend/config/settings.py`, `backend/apps/accounts/models.py`, `backend/apps/accounts/api.py`, `backend/apps/vision/services.py`, `backend/apps/catalog/importer.py`, `backend/apps/valuation/providers.py`, `backend/apps/catalog/reference_data/cert_patterns.py`.
- **Tests:** New SSRF, DNS-rebinding, CGNAT/IPv6/trailing-dot, response-cap, and `cert_number` path-traversal regression tests in `backend/tests/`.
- **Operational Config:** Production deployments using cluster-local Ollama must explicitly set `OLLAMA_ALLOWED_HOSTS` (no longer defaulted when `DEBUG=False`).
