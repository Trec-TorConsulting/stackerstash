# public-marketing-website Specification

## MODIFIED Requirements

### Requirement: Dedicated public routes for SEO and enterprise trust
The system SHALL serve complete, versioned `/privacy`, `/terms`, and `/security` pages plus `/.well-known/security.txt` meeting GDPR, CCPA/CPRA, SaaS billing, AI data-processing, and RFC 9116 vulnerability-disclosure requirements.

#### Scenario: Visitor opens enterprise security and legal disclosure routes
- **WHEN** a visitor navigates directly to `/security`, `/privacy`, or `/terms`
- **THEN** the site renders complete architecture security disclosures (tenant isolation, Fernet BYOK encryption, HMAC-signed media, OWASP protections), privacy policy, or terms of service with links back to `/register` and `/`

#### Scenario: Visitor opens specifications route
- **WHEN** a visitor navigates directly to `/specifications`
- **THEN** the site renders complete technical specifications with navigation links back to `/register` and `/`

#### Scenario: Visitor views early access and launch pages
- **WHEN** a visitor visits `/coming-soon`
- **THEN** the page displays direct sign-up and sign-in access CTAs without non-functional or unpersisted email capture forms

#### Scenario: Privacy Policy discloses GDPR, CCPA, AI, sub-processors, and offline storage
- **WHEN** a visitor views `/privacy`
- **THEN** the page displays the legal entity, effective date, privacy contact, GDPR lawful bases, CCPA/CPRA rights, sub-processor table, Gemini/AI vs. local OCR/Ollama data-flow disclosures, and `localStorage`/IndexedDB/Workbox storage notices

#### Scenario: Terms of Service includes billing, refund, liability, and governing law
- **WHEN** a visitor views `/terms`
- **THEN** the page displays the contracting legal entity, effective date, subscription billing/cancellation/refund terms for paid tiers, Acceptable Use Policy, liability limits, and governing law

#### Scenario: Security page and security.txt provide vulnerability disclosure
- **WHEN** a researcher visits `/security` or requests `/.well-known/security.txt`
- **THEN** `/security` presents a Coordinated Vulnerability Disclosure policy with `security@stackerstash.com` and `/.well-known/security.txt` serves valid RFC 9116 metadata
