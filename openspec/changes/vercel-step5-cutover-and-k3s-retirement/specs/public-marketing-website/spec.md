# Spec Delta

## MODIFIED Requirements

### Requirement: Public subprocessor names match the product
The privacy subprocessor table SHALL NOT call production a homelab or print an internal hostname. It SHALL accurately name Vercel (application hosting and edge delivery), Neon (managed PostgreSQL), Upstash (managed Redis cache and rate limiting), Cloudflare R2 (private object storage), Inngest (background job orchestration), Google Cloud Run (stateless image and OCR processing), Stripe, Resend, Cloudflare Web Analytics, optional Sentry, optional Platform Gemini, and customer-configured BYOK providers, and SHALL NOT invent a processor the product does not call.

#### Scenario: Visitor reads the infrastructure row
- **WHEN** a visitor opens `/privacy`
- **THEN** the subprocessor table contains no `HomeLab` or internal cluster hostname, accurately lists Vercel, Neon, Upstash, Cloudflare R2, Inngest, Google Cloud Run, Stripe, Resend, and Cloudflare Web Analytics, and states that production infrastructure is in the United States

#### Scenario: Visitor sees the email processor
- **WHEN** a visitor reads the subprocessor table
- **THEN** transactional email is attributed to Resend, not to an unnamed "transactional email provider"
