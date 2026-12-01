# Change: Enterprise Legal Disclosures, Privacy Policy, Terms of Service, and Security.txt

## Why
Audit Pod 5B (`pod5b_frontend_marketing_specs.md`) identified two Critical legal compliance gaps and one Medium security disclosure gap on the public marketing site (`frontend/src/pages/MarketingPage.tsx`, `frontend/src/data/marketingCatalog.ts`):
1. **Critically Incomplete Privacy Policy (`P5B-LEGAL-01`, `MarketingPage.tsx:436-469`):** The entire `/privacy` page is ~100 words across three summary cards, omitting legal entity identity, privacy/DPO contact, effective date, GDPR Art. 6/13/14 lawful bases, CCPA/CPRA categories and consumer rights, a sub-processor list, AI/Gemini vs. local Ollama data-flow and retention disclosures, backup/log retention schedules, and client-side storage disclosures (`localStorage`, IndexedDB, Workbox PWA caches).
2. **Critically Incomplete Terms of Service (`P5B-LEGAL-02`, `MarketingPage.tsx:471-500`):** The `/terms` page omits the contracting legal entity, effective date, eligibility, recurring subscription billing/cancellation/refund terms for paid tiers (`$9.99/mo` to `$99.99/mo`), Acceptable Use Policy, IP/self-hosting license boundaries, warranty disclaimers, limitation of liability, indemnification, and governing law/venue.
3. **Missing Vulnerability Disclosure & `security.txt` (`P5B-SEC-01`, `MarketingPage.tsx:396-434`, `marketingCatalog.ts:5`):** `/security` directs researchers to generic `support@stackerstash.com` with no Coordinated Vulnerability Disclosure (CVD) policy, response SLA, or RFC 9116 `/.well-known/security.txt`.

## What Changes
- **MODIFIED (`public-marketing-website`):**
  - Replace the 3-card `/privacy` summary with a full, versioned GDPR/CCPA/CPRA Privacy Policy including legal entity & privacy contact, effective date, lawful bases, consumer rights, sub-processor table, Gemini/AI data-flow & BYOK disclosures, retention schedules, and `localStorage`/IndexedDB/Workbox storage disclosures.
  - Replace the `/terms` stub with a complete Terms of Service covering legal entity, eligibility, recurring billing/cancellation/refund terms, AUP, IP & self-hosted separation, warranty disclaimers, liability caps, and governing law.
  - Add `security@stackerstash.com`, a Coordinated Vulnerability Disclosure policy on `/security`, and RFC 9116 `frontend/public/.well-known/security.txt` (plus Nginx static serving).

## Impact
- Affected capabilities: `public-marketing-website`
- Affected files: `frontend/src/pages/MarketingPage.tsx`, `frontend/src/data/marketingCatalog.ts`, `frontend/src/components/SiteFooter.tsx`, `frontend/public/.well-known/security.txt`, `frontend/nginx.conf`, `frontend/src/__tests__/marketingSeo.test.tsx`
