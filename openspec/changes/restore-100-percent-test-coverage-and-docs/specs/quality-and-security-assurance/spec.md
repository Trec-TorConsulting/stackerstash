## ADDED Requirements

### Requirement: Restored 100% web/backend coverage, 90%+ mobile coverage, and clean test harnesses
The system SHALL enforce 100% backend and 100% frontend coverage with branch thresholds, achieve 90%+ mobile Jest coverage with all suites passing, isolate `localStorage`/`sessionStorage` per test in `test-setup.ts`, and include `mobile/` and `--fail-level WARNING` in `security_and_coverage.sh`.

#### Scenario: Coverage gates and mobile Jest suites pass cleanly
- **WHEN** `scripts/security_and_coverage.sh` executes
- **THEN** backend achieves 100% coverage, frontend achieves 100% coverage, mobile Jest passes all suites at >=90% coverage, and `manage.py check --deploy --fail-level WARNING` exits 0

#### Scenario: Isolated Storage mocks and hardened SEO/Nginx tests
- **WHEN** Vitest runs `frontend/src/test-setup.ts` and `marketingSeo.test.tsx`
- **THEN** `localStorage` and `sessionStorage` use `Map` backing cleared in `afterEach` (preventing `toString` prototype leaks), and `marketingSeo.test.tsx` validates HSTS, Nginx proxy headers, and JSON-LD without `@ts-expect-error`

### Requirement: Comprehensive OWASP regression coverage in test_security_owasp.py
The system SHALL verify trusted-proxy rate limiting, DNS/TOCTOU/IPv6 SSRF defenses, `X-Workspace-Id` and `VIEWER`/`EDITOR` RBAC isolation, signed `/media/s/<exp>/<sig>/...` expiry/traversal, EXIF GPS stripping, Stripe HMAC verification, CORS/CSRF/OpenAPI gating, and mass-assignment rejection.

#### Scenario: Expanded OWASP suite catches bypasses and regressions
- **WHEN** `pytest backend/tests/test_security_owasp.py` runs
- **THEN** all adversarial checks for XFF spoofing, `OLLAMA_URL` DNS SSRF, TOCTOU DNS rebinding, RBAC IDOR, XSS assertions, EXIF GPS stripping, Stripe HMAC, and mass assignment pass
