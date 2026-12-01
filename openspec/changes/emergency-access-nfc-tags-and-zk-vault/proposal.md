# Proposal

## Why

Privacy-conscious bullion stackers routinely avoid cloud trackers because they fear exposing safe locations or total holdings, while simultaneously worrying that their spouse or executor will be unable to access vault records—or will lose 20–50% of estate value—if something happens to them. Additionally, reconciling physical safes, monster boxes, and tubes against digital containers currently requires manual searching. Combining a **Beneficiary "Dead Man's Switch"**, **NFC/QR Physical Container Tags** (offline-capable), **Biometric Lock + Duress Decoy PIN**, and optional **Client-Side Zero-Knowledge E2EE** creates an unmatched security and estate-continuity moat.

## What Changes

- **Beneficiary "Dead Man's Switch" Emergency Access:** Designate 1–2 trusted beneficiaries (`VIEWER` pending). When a beneficiary initiates an emergency request, the owner receives high-priority email/push/SMS alerts over a configurable waiting period (`7`, `14`, or `30` days); if unrejected, read-only vault access unlocks automatically.
- **Physical NFC & QR Safe / Monster Box Tags:** Generate printable QR stickers and write NTAG215 NFC tags mapped to any Container ID (`Safe #1 -> Monster Box B -> Tube 4`). Scanning a tag opens the exact container contents, troy ounces, and rolled-up value—even offline via PWA IndexedDB cache.
- **Biometric App Lock & Decoy PIN:** Local WebAuthn/Biometric app lock with an optional secondary **Decoy PIN** that opens a benign, isolated Decoy Vault under physical duress.
- **Optional Client-Side Zero-Knowledge E2EE Vault Mode:** Encrypt sensitive item notes, physical container/safe locations, and purchase details client-side using WebCrypto (`AES-GCM` + `PBKDF2`/`Argon2` derived from user passphrase) before syncing ciphertext to the cloud.
- **Tiering:** NFC/QR Container Tags & Biometric Lock available on `PLUS`+; Dead Man's Switch, Decoy PIN, and Zero-Knowledge E2EE gated to `UNLIMITED`+ (`DEALER_PRO`, `DEDICATED`).

## Capabilities

### New Capabilities
- `emergency-access-nfc-tags-and-zk-vault`: Beneficiary timed emergency access ("Dead Man's Switch"), offline-capable NFC/QR physical container tags, Biometric Lock + Decoy PIN, and client-side Zero-Knowledge E2EE vault encryption.

### Modified Capabilities
- None.

## Impact

- Backend: `security_estate` module (`EmergencyBeneficiary`, `EmergencyAccessRequest`, `ContainerTag`, `ZkVaultKeyMetadata`), scheduled waiting-period expiry task, and opaque E2EE ciphertext fields on items/containers.
- Frontend/PWA/Native: Web NFC / QR container scanner, NTAG215 writer, WebAuthn/Biometric + Decoy PIN lock screen, WebCrypto E2EE key derivation & transparent encrypt/decrypt layer, and Emergency Access management UI.
- Security: Server never receives the user's E2EE passphrase or plaintext private keys; emergency access for E2EE vaults supports optional Shamir/wrapped recovery key escrow or unencrypted Estate Packet fallback.
