# Spec Delta

## ADDED Requirements

### Requirement: Public subprocessor names match the product
The privacy subprocessor table SHALL NOT call production a homelab or print an internal hostname. It SHALL name Stripe, Resend, Cloudflare Web Analytics, optional Sentry, and optional S3-compatible object storage, and SHALL NOT invent a processor the product does not call.

#### Scenario: Visitor reads the infrastructure row
- **WHEN** a visitor opens `/privacy`
- **THEN** the hosting row does not contain `HomeLab` or an internal cluster hostname, and it states that production infrastructure is in the United States

#### Scenario: Visitor sees the email processor
- **WHEN** a visitor reads the subprocessor table
- **THEN** transactional email is attributed to Resend, not to an unnamed "transactional email provider"
