# Tasks

- [ ] Create `backend/config/safe_http.py` with `PinnedSSRFSafeTransport`, `ip.ipv4_mapped` unpacking, `ip.is_global` enforcement, TLS SNI preservation, `follow_redirects=False`, `trust_env=False`, and bounded streaming helper.
- [ ] Update `backend/config/settings.py` so `OLLAMA_ALLOWED_HOSTS` defaults to `""` when `DEBUG=False` and configure `OLLAMA_ALLOWED_PORTS`.
- [ ] Harden `validate_ollama_url` in `backend/apps/accounts/models.py` to strip trailing dots, reject paths/queries/fragments, enforce `OLLAMA_ALLOWED_PORTS`, and reject non-global IPs including CGNAT and IPv4-mapped IPv6.
- [ ] Update `_post_ollama_chat` in `backend/apps/vision/services.py` to use `PinnedSSRFSafeTransport`, enforce a `2 MB` response cap, and return opaque error messages without leaking raw socket/HTTP details.
- [ ] Update `_validate_public_http_url` and `_download_and_validate_photo` in `backend/apps/catalog/importer.py` to use `PinnedSSRFSafeTransport` across redirect hops, pre-check `Content-Type: image/*` (excluding `image/svg+xml`), and enforce `img.format` allowlist.
- [ ] Add `^[A-Za-z0-9.-]{3,32}$` validation and `urllib.parse.quote(..., safe="")` encoding for `cert_number` in `backend/apps/valuation/providers.py` (`lookup_pcgs_cert`, `lookup_psa_cert`), `backend/apps/catalog/reference_data/cert_patterns.py` (`build_cert_verification_url`), and `backend/apps/vision/services.py` (`_normalize_candidate`).
- [ ] Add comprehensive SSRF, DNS-rebinding, response-cap, and `cert_number` path-traversal tests and verify `100%` coverage.
