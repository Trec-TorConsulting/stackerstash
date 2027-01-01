## ADDED Requirements

### Requirement: Consistent 2x2 flip coin-window framing across obverse and reverse
When capturing a coin housed in a 2x2 cardboard or plastic flip across Step 1 (obverse) and Step 2 (reverse), the native capture assist SHALL apply consistent coin-window framing and auto-zoom targeting on both steps so the reverse coin is not captured at a substantially smaller scale than the obverse.

#### Scenario: Reverse 2x2 flip capture matches obverse coin scale
- **WHEN** a collector captures a coin in a 2x2 flip on Step 1 and flips it for Step 2
- **THEN** Step 2 framing and auto-zoom target the inner coin window consistently with Step 1 rather than reverting to wide cardboard-frame zoom

### Requirement: Speculative front-side preparation during reverse flip
While the collector flips the collectible between Step 1 (obverse) and Step 2 (reverse), the native capture flow SHALL begin normalizing the obverse image in the background so `ScanReviewScreen` can trigger identification immediately after Step 2 completes.

#### Scenario: Obverse normalization completes before or alongside reverse capture
- **WHEN** Step 1 captures the obverse photo and transitions to Step 2
- **THEN** obverse normalization runs asynchronously in the background and its normalized URI is reused by `ScanReviewScreen` without blocking the Step 2 camera preview
