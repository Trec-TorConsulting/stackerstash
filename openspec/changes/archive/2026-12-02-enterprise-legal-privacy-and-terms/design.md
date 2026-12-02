# Design: Enterprise Legal Disclosures, Privacy Policy, Terms of Service, and Security.txt

## Architectural Decisions

### 1. Structured Legal Content Catalog (`frontend/src/data/marketingCatalog.ts`, `MarketingPage.tsx`)
- Extract structured legal metadata (`LEGAL_ENTITY_NAME`, `LEGAL_EFFECTIVE_DATE`, `PRIVACY_EMAIL`, `SECURITY_EMAIL`, `SUBPROCESSORS`) into `marketingCatalog.ts` (or a dedicated `legalCatalog.ts`) so both `/privacy`, `/terms`, `/security`, and `SiteFooter.tsx` stay consistent and testable.
- Render `/privacy` (`MarketingPage.tsx:436-469`) with clear, scannable sections:
  1. Effective Date, Version & Data Controller Identity
  2. Information Collected & GDPR Art. 6 Lawful Bases
  3. AI Vision & BYOK Data Processing (explicitly distinguishing local RapidOCR/Ollama vs. Google Gemini / OpenRouter / Groq / external market APIs)
  4. Sub-Processor Directory (Infrastructure/Hosting, Stripe Billing, Transactional Email, Optional AI/Market APIs)
  5. Client-Side Storage & Offline Caches (`localStorage` JWT/workspace state, IndexedDB `stackerstash-offline`, Workbox Cache Storage — no ad/tracking cookies)
  6. Data Retention, Backups & Account Deletion/Export
  7. GDPR & CCPA/CPRA Rights & Contact Workflow
- Render `/terms` (`MarketingPage.tsx:471-500`) with:
  1. Contracting Entity, Effective Date & Eligibility
  2. Hosted Plans, Recurring Billing, Cancellation & Refund Policy (`Free`, `Plus`, `Unlimited`, `Dedicated Server`)
  3. Self-Hosted Deployment License Boundary
  4. Acceptable Use Policy & Appraisal/Grading Estimate Disclaimers
  5. Intellectual Property, Warranty Disclaimers, Limitation of Liability, Indemnification & Governing Law

### 2. Coordinated Vulnerability Disclosure & `/.well-known/security.txt` (`P5B-SEC-01`)
- Add `SECURITY_EMAIL = "security@stackerstash.com"` in `marketingCatalog.ts` and update `/security` (`MarketingPage.tsx:396-434`) with a CVD policy, triage SLA, transport/backup/session security summary, and link to `/.well-known/security.txt`.
- Create `frontend/public/.well-known/security.txt` following RFC 9116 (`Contact: mailto:security@stackerstash.com`, `Expires:`, `Preferred-Languages: en`, `Policy: https://stackerstash.com/security`, `Canonical: https://stackerstash.com/.well-known/security.txt`).
- Ensure `frontend/nginx.conf` serves `/.well-known/security.txt` with `text/plain; charset=utf-8` and security headers, and exclude `/.well-known/` from Workbox `navigateFallbackDenylist` in `frontend/vite.config.ts`.
