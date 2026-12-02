# Tasks: Enterprise Legal Disclosures, Privacy Policy, Terms of Service, and Security.txt

## 1. Legal Metadata & Privacy Policy (`/privacy`)
- [x] 1.1 Define legal entity, effective date, `privacy@stackerstash.com`, `security@stackerstash.com`, and sub-processor table constants in `frontend/src/data/marketingCatalog.ts` (and update `SiteFooter.tsx:73` copyright).
- [x] 1.2 Replace the 3-card `/privacy` summary in `frontend/src/pages/MarketingPage.tsx:436-469` with full GDPR/CCPA/CPRA disclosures: lawful bases, consumer rights, sub-processors, AI/Gemini vs. local OCR/Ollama data-flow boundary, retention schedules, and `localStorage`/IndexedDB/Workbox storage disclosures.

## 2. Terms of Service (`/terms`)
- [x] 2.1 Replace the `/terms` stub in `frontend/src/pages/MarketingPage.tsx:471-500` with complete Terms of Service covering contracting entity, eligibility, recurring subscription billing/cancellation/refund terms, AUP, self-hosting separation, warranty disclaimers, limitation of liability, indemnification, and governing law.

## 3. Security Page & `/.well-known/security.txt`
- [x] 3.1 Update `/security` in `frontend/src/pages/MarketingPage.tsx:396-434` with `security@stackerstash.com`, Coordinated Vulnerability Disclosure policy, response SLA, and transport/backup/auth posture.
- [x] 3.2 Add RFC 9116 `frontend/public/.well-known/security.txt`, verify Nginx static serving in `frontend/nginx.conf`, and exclude `/.well-known/` from Workbox `navigateFallbackDenylist` in `frontend/vite.config.ts`.

## 4. Verification
- [x] 4.1 Add Vitest assertions in `frontend/src/__tests__/marketingSeo.test.tsx` verifying `/privacy`, `/terms`, `/security`, and `/.well-known/security.txt` render required disclosures and valid RFC 9116 fields.
- [x] 4.2 Run `npm test` and `npm run build` in `frontend/` to confirm prerendered `/privacy`, `/terms`, and `/security` HTML pages pass all checks.
