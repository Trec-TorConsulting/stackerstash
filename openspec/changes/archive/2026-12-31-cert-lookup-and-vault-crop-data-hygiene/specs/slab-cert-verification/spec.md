## ADDED Requirements

### Requirement: Zero-token cert lookup runs even when Ask before BYOK is enabled
On mobile `ScanReviewScreen`, when on-device Vision OCR or live barcode scanning detects a slab `cert_number` (or `prefilledCert` is present) and the device is online, the client SHALL NOT short-circuit to `LOCAL_OFFLINE_CORPUS` before attempting the server's zero-token `CERT_LOOKUP` stage, while still withholding paid BYOK Vision AI escalation when `Ask before BYOK` is enabled.

#### Scenario: Slab cert detected with Ask before BYOK enabled
- **WHEN** `Ask before BYOK` is enabled, the device is online, and on-device OCR/barcode detects a slab cert number
- **THEN** `ScanReviewScreen` calls `api.identifyImages` with `allowAiEscalation: false` and `barcodeHint` so the backend runs `CERT_LOOKUP` (0 AI tokens) instead of returning a local corpus guess
