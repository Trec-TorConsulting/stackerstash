# emergency-access-nfc-tags-and-zk-vault Specification

## Purpose

Defines Beneficiary "Dead Man's Switch" timed emergency access, offline-capable NFC/QR physical container tags, Biometric App Lock with Duress Decoy PIN, and optional Client-Side Zero-Knowledge E2EE vault encryption.

## ADDED Requirements

### Requirement: Beneficiary Dead Man's Switch emergency access
The system SHALL allow `UNLIMITED`+ vault owners to designate trusted emergency beneficiaries with a configurable waiting period (`7`, `14`, or `30` days), notify the owner immediately when access is requested, and grant read-only `VIEWER` access automatically if the owner does not reject before expiry.

#### Scenario: Beneficiary request triggers waiting period and auto-unlocks
- **WHEN** a designated beneficiary initiates an emergency access request with a `14`-day waiting period and the owner does not reject within `14` days
- **THEN** the system dispatches owner alerts at initiation and midpoint, and automatically transitions the request to `GRANTED` (`VIEWER` role) upon expiry

#### Scenario: Owner rejects emergency request before expiry
- **WHEN** the vault owner clicks **Deny Emergency Request** during the active waiting period
- **THEN** the system immediately cancels the request (`REJECTED`) and logs the security event without granting vault access

### Requirement: Physical NFC and QR container tags
The system SHALL generate printable QR labels and writeable NTAG215 NFC payloads (`stackerstash://container/<uuid>`) for physical containers so tapping or scanning a safe, monster box, or tube opens its exact contents and rolled-up totals, including offline via PWA cache.

#### Scenario: Scanning monster box NFC tag offline displays cached contents
- **WHEN** a user taps an NFC-tagged Monster Box while the PWA is offline
- **THEN** the app resolves the container UUID from IndexedDB and displays the container's items, troy ounces, and cached valuation

### Requirement: Biometric app lock and duress Decoy PIN
The system SHALL support WebAuthn/device Biometric App Lock on PWA and native clients plus an optional secondary **Decoy PIN** that unlocks an isolated, benign Decoy Vault without revealing real vaults or balances.

#### Scenario: Entering Decoy PIN opens isolated Decoy Vault
- **WHEN** a user with Biometric/PIN Lock enabled enters their configured Decoy PIN at the lock screen
- **THEN** the client unlocks only the benign Decoy Vault and hides all real vaults, containers, and alerts

### Requirement: Client-side Zero-Knowledge E2EE vault mode
The system SHALL offer an optional client-side Zero-Knowledge E2EE mode for `UNLIMITED`+ vaults that encrypts sensitive item notes, container/safe locations, and purchase metadata in the browser (`AES-256-GCM`) before upload, storing only opaque ciphertext on the server.

#### Scenario: E2EE vault stores only ciphertext on server
- **WHEN** a user enables Zero-Knowledge E2EE with a passphrase and saves an item with location `"Floor safe #2"` and purchase price `"$2,450"`
- **THEN** the client derives the key via WebCrypto, encrypts the sensitive payload locally, and sends only `encrypted_blob` + `iv` + `key_salt` to the API
