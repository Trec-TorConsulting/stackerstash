# Design

## Context

Stackers Stash's privacy-first architecture (OSS self-hosted + BYOK AI) already attracts privacy-focused stackers, but SaaS users still hesitate to store safe locations in plaintext. Meanwhile, estate continuity ("what happens if I pass away?") is a top pain point.

## Goals / Non-Goals

- **Goals:**
  - Zero-Knowledge E2EE where the server cannot decrypt `encrypted_blob` fields.
  - Seamless offline container inspection via NFC/QR deep links.
  - Tamper-evident, auditable Dead Man's Switch with multi-channel owner notifications.
- **Non-Goals:**
  - Recovering a lost E2EE passphrase without a user-saved Recovery Key (true zero-knowledge means no server-side password reset of encrypted blobs).
  - Encrypting public catalog taxonomy or spot-valuation math inputs needed for server-side spot-value aggregation (users choose which fields are E2EE-wrapped).

## Decisions

1. **WebCrypto E2EE Envelope:** Derive a 256-bit Data Encryption Key (DEK) wrapped by a Key Encryption Key (KEK) derived from the user's passphrase (`PBKDF2-SHA256`, 600k iterations, or Argon2id WASM). Store `wrapped_dek`, `kdf_salt`, and `encrypted_blob` (`AES-256-GCM`).
2. **E2EE + Dead Man's Switch Compatibility:** When enabling E2EE alongside a Dead Man's Switch, the owner may optionally generate a Beneficiary Recovery Code (printed/shared offline with the beneficiary) or escrow a split key so the beneficiary can decrypt upon `GRANTED`.
3. **Decoy Vault Isolation:** Maintain a lightweight local/server-flagged `is_decoy=True` vault with a separate session unlock state on the client so entering the Decoy PIN never fetches or hydrates real vault IDs into memory.

## Data Model & API Surface

- `EmergencyBeneficiary`: `id`, `vault`, `beneficiary_email`, `waiting_days` (`7|14|30`), `status`.
- `EmergencyAccessRequest`: `id`, `beneficiary`, `requested_at`, `unlocks_at`, `status` (`PENDING`, `REJECTED`, `GRANTED`, `CANCELLED`).
- `ContainerTag`: `id`, `container`, `tag_uid`, `tag_type` (`NFC_NTAG215`, `QR`), `deep_link_slug`.
- `VaultEncryptionConfig`: `vault`, `is_e2ee_enabled`, `kdf_salt`, `wrapped_dek`, `key_check_hash`.
- Endpoints: `/api/v1/security/emergency-beneficiaries/`, `/api/v1/security/emergency-requests/`, `/api/v1/containers/{id}/tags/`, `/api/v1/vaults/{id}/e2ee/`.

## Risks / Trade-offs

- **User Forgets E2EE Passphrase:** Mitigated by mandatory Recovery Key download/verification step before activating E2EE.
- **Web NFC Browser Support:** Web NFC (`NDEFReader`) is Android Chrome-only; iOS Safari/PWA falls back gracefully to QR camera scan + native mobile NFC module.
