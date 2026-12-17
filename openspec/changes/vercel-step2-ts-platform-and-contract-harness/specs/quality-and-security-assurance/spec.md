# Spec Delta

## ADDED Requirements

### Requirement: Enforced TypeScript API coverage, typecheck, audit, and OWASP regression gates
`scripts/security_and_coverage.sh` and `.github/workflows/ci.yml` SHALL enforce `tsc --noEmit`, lint, `npm audit --audit-level=high`, `100%` Vitest line/statement/function coverage (`>= 90%` branch) on `api-ts/` and `packages/*`, and an automated TypeScript OWASP Top 10 security regression suite mirroring `backend/tests/test_security_owasp.py`.

#### Scenario: TypeScript API regression fails CI on coverage drop or OWASP check failure
- **WHEN** a pull request drops `api-ts/` or `packages/*` coverage below `100%` statements/lines/functions or breaks an OWASP isolation/SSRF/JWT/traversal assertion
- **THEN** `scripts/security_and_coverage.sh` and `.github/workflows/ci.yml` fail and block merge to `main`
