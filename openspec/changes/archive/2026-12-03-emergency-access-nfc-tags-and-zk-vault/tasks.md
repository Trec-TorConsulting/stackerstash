# Tasks

## 1. Beneficiary Dead Man's Switch
- [x] 1.1 Add `EmergencyBeneficiary` and `EmergencyAccessRequest` models with `7`/`14`/`30`-day waiting periods and owner notification hooks.
- [x] 1.2 Implement periodic background task to send midpoint reminders and auto-grant `VIEWER` access on expiry unless rejected.
- [x] 1.3 Build Emergency Access settings UI (add beneficiary, test/deny request, beneficiary request portal).

## 2. Physical NFC & QR Container Tags
- [x] 2.1 Implement `ContainerTag` model, printable QR sticker PDF/SVG generator, and `stackerstash://container/<uuid>` deep-link routing.
- [x] 2.2 Build Web NFC (`NDEFReader`) writer/reader + QR fallback and offline IndexedDB container lookup.

## 3. Biometric Lock, Decoy PIN & Zero-Knowledge E2EE
- [x] 3.1 Implement WebAuthn/Biometric app lock screen and isolated Decoy PIN vault switcher.
- [x] 3.2 Implement `VaultEncryptionConfig` API and client-side WebCrypto `AES-256-GCM` encrypt/decrypt wrapper for sensitive item/container fields.
- [x] 3.3 Add unit/integration tests for Dead Man's Switch state machine, offline container tag lookup, E2EE ciphertext storage, and `UNLIMITED` tier gate.
