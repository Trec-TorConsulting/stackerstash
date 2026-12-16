# Spec Delta

## ADDED Requirements

### Requirement: Init ID uses non-AI knowledge before Vision AI
After image-hash, barcode/QR, and OCR, identify SHALL query global learnings and static packs before text-LLM or Vision AI. A confident grounded hit SHALL resolve without Vision AI. Non-BYOK workspaces SHALL still read the shared learning pool.

#### Scenario: OCR plus global learning identifies without Vision AI
- **WHEN** OCR extracts a year and denomination that match a global learning or static pack row for a known coin identity
- **THEN** identify returns that candidate without calling Vision AI

#### Scenario: Non-BYOK vault benefits from community learning
- **WHEN** a workspace without vision BYOK identifies an item whose set or identity was previously learned into the global cache by another vault’s BYOK contribution
- **THEN** identify may resolve from the global cache/static pack without Vision AI and without requiring BYOK on the current vault

#### Scenario: Vision AI only after non-AI miss
- **WHEN** image-hash, OCR, cert, global learnings, and static packs cannot confidently resolve the item
- **THEN** the system may escalate to text-only LLM and/or Vision AI per the existing cascade rules
