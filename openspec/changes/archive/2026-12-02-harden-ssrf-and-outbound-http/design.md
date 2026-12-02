# Design

## Architecture & Decisions
1. **Shared DNS-Pinned Transport (`backend/config/safe_http.py`)**:
   - Implement a custom `httpcore.NetworkBackend` / `httpx.HTTPTransport` (`PinnedSSRFSafeTransport`) that intercepts `connect_tcp(host, port, ...)`.
   - Resolve `socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)` once at connection time.
   - Unless `(normalized_host, port)` matches an explicit operator allowlist (`OLLAMA_ALLOWED_HOSTS` / `OLLAMA_ALLOWED_PORTS`), inspect every resolved IP: unpack `ip = ip.ipv4_mapped or ip` and require `ip.is_global` (which blocks RFC1918, loopback, link-local `169.254.0.0/16`, CGNAT `100.64.0.0/10`, ULA `fc00::/7`, AWS IPv6 IMDS `fd00:ec2::254`, multicast, reserved, and unspecified).
   - Connect directly to the first validated IP address while passing `sni_hostname=host` for TLS and preserving the `Host` header, eliminating TTL=0 DNS rebinding TOCTOU.
2. **Strict `validate_ollama_url` (`backend/apps/accounts/models.py:268-341`)**:
   - Strip trailing dots: `hostname = parsed.hostname.strip().lower().rstrip(".")`.
   - Reject non-empty `parsed.path` (other than `""` or `"/"`), `parsed.params`, `parsed.query`, and `parsed.fragment`.
   - Restrict ports to `OLLAMA_ALLOWED_PORTS` (default `{80, 443, 11434}`).
   - In `backend/config/settings.py:191-199`, default `OLLAMA_ALLOWED_HOSTS` to `""` when `not DEBUG` (retaining `localhost,127.0.0.1` only when `DEBUG=True`).
3. **Bounded Streaming & Opaque Errors**:
   - `_post_ollama_chat` (`backend/apps/vision/services.py:460-489`) uses `httpx.Client(timeout=timeout, follow_redirects=False, trust_env=False, transport=PinnedSSRFSafeTransport(...))`, streams response chunks up to `2 * 1024 * 1024` bytes, and maps network/HTTP failures to opaque `"Ollama provider unavailable"` errors.
   - `_download_and_validate_photo` (`backend/apps/catalog/importer.py:556-644`) uses `PinnedSSRFSafeTransport`, checks `Content-Type` starts with `image/` and is not `image/svg+xml` before reading body chunks, and validates `img.format` in `{"JPEG", "PNG", "WEBP", "HEIF", "HEIC", "MPO"}`.
4. **Cert Number Validation & Encoding**:
   - Add a shared validator `validate_cert_number(cert: str) -> str` enforcing `^[A-Za-z0-9.-]{3,32}$`, invoked in `lookup_pcgs_cert`, `lookup_psa_cert`, `build_cert_verification_url`, and `_normalize_candidate`, and always use `urllib.parse.quote(cert, safe="")` when building URLs.

## File-Level Plan
- `backend/config/safe_http.py` (New): `is_global_ip`, `validate_and_resolve_host`, `PinnedSSRFSafeTransport`, `create_safe_httpx_client`, `read_bounded_response`.
- `backend/config/settings.py`: Default `OLLAMA_ALLOWED_HOSTS` to `""` when `not DEBUG`; add `OLLAMA_ALLOWED_PORTS`.
- `backend/apps/accounts/models.py`: Harden `validate_ollama_url` (trailing dot, path/query/fragment rejection, port allowlist, `ip.is_global`).
- `backend/apps/vision/services.py`: Update `_post_ollama_chat` to use `create_safe_httpx_client`, `2 MB` stream cap, and opaque error reporting; validate `cert_number` in `_normalize_candidate`.
- `backend/apps/catalog/importer.py`: Update `_download_and_validate_photo` to use `create_safe_httpx_client`, `Content-Type` pre-check, and `img.format` allowlist.
- `backend/apps/valuation/providers.py` & `backend/apps/catalog/reference_data/cert_patterns.py`: Validate and `quote(..., safe="")` `cert_number` in `lookup_pcgs_cert`, `lookup_psa_cert`, and `build_cert_verification_url`.

## Risks & Mitigations
- **Self-hosted Ollama on `localhost` / cluster DNS**: Operators running Ollama on `127.0.0.1` or `ollama.ollama.svc.cluster.local` in production must explicitly set `OLLAMA_ALLOWED_HOSTS`. Document this clearly in deployment env templates.
- **TLS SNI with IP-pinned connections**: Passing `extensions={"sni_hostname": hostname}` to `httpcore` ensures HTTPS certificates validate against the original hostname rather than the pinned IP.

## Verification Plan
- Unit tests in `backend/tests/` mocking `socket.getaddrinfo` to verify blocking of `100.64.0.1`, `::ffff:169.254.169.254`, `fd00:ec2::254`, trailing-dot hostnames, decimal/hex/octal IPs, `?#` URLs, and disallowed ports.
- Integration tests verifying DNS-pinned connection reuse (no second DNS lookup), `2 MB` Ollama response cap, `Content-Type: image/svg+xml` rejection in `importer.py`, and `cert_number` traversal rejection (`../`, `?`) in PCGS/PSA lookups.
