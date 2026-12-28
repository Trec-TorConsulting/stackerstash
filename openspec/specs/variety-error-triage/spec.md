# variety-error-triage Specification

## Purpose

Provides clean-room schematic die-marker overlays, interactive zoom-loupe inspection checkpoints, and an offline PMD vs. Mint Error triage decision tree that persists structured outcomes directly onto each item's indexed fields.

## Requirements

### Requirement: Clean-room schematic die-marker overlays
The system SHALL render clean-room schematic SVG die-marker zone overlays (normalized obverse/reverse coordinates, clock-face cues, and concise original diagnostic prompts) alongside an interactive zoom loupe on the user's captured photo whenever a scanned or viewed item matches a known variety or error.

#### Scenario: User views die-marker overlay for a known variety date
- **WHEN** a user scans or opens a `1955` Lincoln Cent, `1937-D` Buffalo Nickel, or `1942/41` Mercury Dime matching a variety entry
- **THEN** the Web PWA and Native Mobile UI display a schematic SVG overlay highlighting the relevant obverse or reverse zone with a clock-face cue and diagnostic prompt next to a zoomable view of the user's photo, without bundling copyrighted reference photographs

#### Scenario: Overlay bundle remains offline and compact
- **WHEN** schematic overlay definitions are loaded offline on Web or Mobile
- **THEN** total overlay geometry metadata is under 50 KB compressed and renders with zero network requests

### Requirement: Interactive PMD vs. Mint Error triage decision tree
The system SHALL provide an offline-capable, step-by-step PMD vs. Mint Error triage decision tree grounded in standardized planchet, striking, die-error, and post-mint-damage taxonomy inside both Scan & Add and Item Detail flows on Web and Mobile.

#### Scenario: Beginner triages machine doubling as PMD
- **WHEN** a user selects "Flat, shelf-like doubling affecting the mint mark" in the triage wizard
- **THEN** the wizard classifies the result as `error_classification = PMD`, `pmd_type = MACHINE_DOUBLING`, and `attribution_status = PMD_RULED_OUT`, and offers a one-tap action to save those indexed fields onto the item

#### Scenario: Collector confirms a true die variety
- **WHEN** a user completes the triage tree indicating rounded, raised doubling on primary design devices and selects a matching catalog code (e.g., `FS-101`)
- **THEN** the wizard sets `attribution_status = CONFIRMED`, `error_classification = DIE_VARIETY`, `pmd_type = NONE`, and records `USER` provenance so future automated hydration does not overwrite the selection

### Requirement: Web and Mobile parity for attribution entry and triage
The system SHALL expose editable attribution inputs (`fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, `breen_number`, `snow_number`, `error_type`, `error_classification`, `pmd_type`, `attribution_status`), die-marker overlays, and PMD triage controls on both Web PWA and Native Mobile clients.

#### Scenario: Mobile scan review and item editing match Web capabilities
- **WHEN** a collector reviews a scanned coin or edits an existing coin on iOS or Android
- **THEN** they can enter or confirm `fs_number`, `vam_number`, `overton_number`, `sheldon_number`, `coneca_number`, and PMD triage fields and filter/sort their vault by those fields

### Requirement: Expanded attribution catalog and die marker overlays
`data/corpus/varieties_and_errors.csv` SHALL contain at least 400 clean-room attribution rows spanning VAM (Morgan/Peace), Overton, Sheldon, FS Cherrypickers', and Error-Ref categories, and `data/corpus/die_marker_overlays.json` SHALL contain at least 30 key-date/variety overlay entries.

#### Scenario: Expanded varieties compile with valid catalog indices
- **WHEN** `compile_static_corpus.py` runs
- **THEN** `varieties_and_errors` contains at least 400 rows including expanded VAM, Overton, Sheldon, and FS codes with zero static USD prices

### Requirement: Expanded Varieties Taxonomy and 150+ Die Marker Overlays
The corpus SHALL include at least 750 clean-room variety and error rows in `varieties_and_errors.csv` (leaving `year` blank for generic errors) and at least 150 SVG die marker overlays mirrored identically to frontend and mobile data bundles.

#### Scenario: Web and Mobile overlay bundles stay synchronized
- **WHEN** die marker overlays are expanded and compiled
- **THEN** `data/corpus/die_marker_overlays.json`, `frontend/src/data/dieMarkerOverlays.json`, and `mobile/src/data/dieMarkerOverlays.json` contain identical content with at least 150 entries
