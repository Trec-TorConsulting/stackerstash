# Spec Delta

## Purpose
Hardens outbound HTTP integrations (`OLLAMA_URL`, remote CSV photo imports, and PCGS/PSA certification lookups) against DNS rebinding, alternate IP encodings, CGNAT/IPv6 internal networks, unbounded response DoS, and URL path traversal.

## MODIFIED Requirements

### Requirement: SSRF protection for remote CSV photo imports
When importing photos from remote URLs during CSV migration, the system SHALL block non-HTTP(S) schemes, connect via a DNS-pinned transport that validates every resolved IP (`ip.is_global` after unpacking `ipv4_mapped`), re-validate every redirect hop, pre-check `Content-Type: image/*` (excluding SVG), and abort downloads exceeding `5 MB`.

#### Scenario: Internal or cloud-metadata URL blocked during CSV photo import
- **WHEN** a CSV import row specifies a photo URL targeting `http://127.0.0.1/...`, `http://169.254.169.254/latest/meta-data/`, `http://10.0.0.5/...`, or `file:///etc/passwd`
- **THEN** the importer refuses the outbound request, skips attaching any photo, and records a non-fatal warning on the import result

#### Scenario: Oversized remote response rejected during streaming
- **WHEN** a remote image URL responds with more than `5 MB` of data
- **THEN** the importer aborts reading the stream without buffering the oversized payload and logs a warning

#### Scenario: DNS rebinding and CGNAT/IPv6 targets blocked during CSV photo import
- **WHEN** a CSV import row specifies a photo URL resolving to `100.64.0.1` (CGNAT), `fd00:ec2::254`, `[::ffff:169.254.169.254]`, or a domain attempting TTL=0 DNS rebinding
- **THEN** the DNS-pinned transport rejects the non-global IP or pins the validated public IP at socket connection time, skips attaching any photo, and records a non-fatal warning

#### Scenario: Non-image Content-Type or oversized response rejected before buffering
- **WHEN** a remote photo URL responds with `Content-Type: text/html` or `image/svg+xml`, or streams more than `5 MB`
- **THEN** the importer aborts the stream before buffering the body and records a warning

### Requirement: SSRF protection and response sanitization for Ollama BYOK URLs
The system SHALL normalize `OLLAMA_URL` (stripping trailing dots, rejecting paths/queries/fragments, and restricting ports), default `OLLAMA_ALLOWED_HOSTS` to empty when `DEBUG=False`, execute requests over a DNS-pinned transport with `follow_redirects=False` and `trust_env=False`, cap responses at `2 MB`, and return opaque error messages.

#### Scenario: Cloud metadata or cluster service URL rejected on Ollama credential save and execution
- **WHEN** a vault owner attempts to save `http://169.254.169.254/latest/meta-data` or `http://postgresql.postgresql.svc.cluster.local:5432` as `OLLAMA_URL` (or triggers identification with a disallowed host)
- **THEN** the system rejects the URL with HTTP 400 on save and refuses to send any outbound HTTP request during identification or auto-sort

#### Scenario: Non-JSON or error responses from Ollama do not leak raw upstream bodies
- **WHEN** a configured Ollama endpoint returns an HTTP error or non-JSON body during Vision AI identification
- **THEN** the recorded provider error reports only the sanitized status/reason without echoing raw upstream response content to the client

#### Scenario: Trailing-dot, alternate IP, CGNAT, or query-fragment injection rejected for OLLAMA_URL
- **WHEN** a user saves or invokes `OLLAMA_URL` with `http://metadata.google.internal.`, `http://2852039166`, `http://100.64.0.1:11434`, `http://127.0.0.1:6379` (in production), or `https://ollama.example.com/?#`
- **THEN** `validate_ollama_url` or the DNS-pinned transport rejects the request and no outbound connection is made to internal or non-allowlisted hosts/ports

#### Scenario: Unbounded Ollama response capped and raw socket errors suppressed
- **WHEN** an Ollama endpoint returns a body exceeding `2 MB` or raises a connection/TLS error
- **THEN** the client aborts streaming at `2 MB` and returns an opaque `"Ollama provider unavailable"` error without leaking internal hostnames, ports, or upstream bodies

## ADDED Requirements

### Requirement: Strict cert_number validation and URL encoding for grading APIs
The system SHALL validate `cert_number` against `^[A-Za-z0-9.-]{3,32}$` and percent-encode path segments with `urllib.parse.quote(..., safe="")` before calling PCGS/PSA APIs or constructing cert verification URLs.

#### Scenario: Path traversal or query injection in cert_number rejected before external request
- **WHEN** a user or OCR/LLM candidate supplies `cert_number` containing `../`, `?`, `#`, or whitespace for a PCGS or PSA lookup
- **THEN** the system rejects the malformed `cert_number` before issuing any authenticated HTTP request to `api.pcgs.com` or `api.psacard.com`
