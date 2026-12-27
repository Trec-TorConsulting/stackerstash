# numismatic-specs-enrichment Specification

## Purpose
Stores and enriches structured numismatic and physical specifications for coins, bullion, and paper currency so collectors have accurate mintage, composition, dimension, variety, and catalog metadata.

## Requirements

### Requirement: Structured numismatic specification fields
The system SHALL persist structured numismatic specification attributes on `CollectionItem` (or an attached JSON/related specification record) including `mint_mark`, `mintage`, `variety`, `composition`, `gross_weight_grams`, `diameter_mm`, `thickness_mm`, `edge_type`, `designer`, and `catalog_numbers`.

#### Scenario: Creating or updating an item with coin specs
- **WHEN** a user submits or edits `mint_mark`, `mintage`, `variety`, `composition`, `diameter_mm`, or `catalog_numbers` on an item
- **THEN** the system validates and persists those fields and returns them in `ItemOut`

### Requirement: Automatic spec enrichment during appraisal
The system SHALL populate empty non-USER specification fields during appraisal from local static reference first when matched, then PCGS/Numista (when configured), then AI `inferred_specs`, preserve USER variety/mintage/attributions, return matched static records without `AttributeError` on varieties, preserve `VINTAGE_BAR` as `"BAR"`, and search beyond the first 200 database rows.

#### Scenario: Auto-populating specs for a coin missing mintage and diameter
- **WHEN** an appraisal runs for a coin whose `mintage` and `diameter_mm` are empty and Numista or PCGS returns matching catalog specs
- **THEN** the system populates the empty specification fields and marks their provenance in the item's spec metadata

#### Scenario: Preserving user-entered variety or mintage
- **WHEN** a user has manually entered a `variety` (e.g., `VAM-14A`) or `mintage` on an item and runs an appraisal
- **THEN** the system preserves the user's manually entered value instead of overwriting it with external catalog data

#### Scenario: Seeded Mercury Dime DB record matched
- **WHEN** `match_static_reference` is called for `"1916-D Mercury Dime"`
- **THEN** it reads `varieties` safely from `extra_specs`, returns the `StaticNumismaticSpec` record with `diameter_mm` and `composition`, and does not swallow `AttributeError`

#### Scenario: Vintage bullion bar item kind preserved
- **WHEN** `match_static_reference` matches a `StaticNumismaticSpec` with `item_kind == "VINTAGE_BAR"`
- **THEN** the returned category is `"BAR"` rather than `"COIN"`

#### Scenario: Static match applied before external catalogs
- **WHEN** appraisal has both a confident static match and Numista data for different empty fields
- **THEN** empty fields present on the static match are filled from static provenance and remaining empties may still be filled from Numista

### Requirement: Physical verification context for collectors
The system SHALL apply word-boundary country matching, exact fractional-dollar denomination precedence, denomination-gated Canadian silver rules, complete Air-Tite capsule tiers, and all mint security feature mappings.

#### Scenario: Inspecting physical specs on an item detail page
- **WHEN** a collector opens an item with populated physical specifications
- **THEN** the Numismatic Specs section displays gross weight (g), diameter (mm), thickness (mm), edge type, and alloy composition

#### Scenario: Australian coin not misclassified as US
- **WHEN** deterministic enrichment runs for a coin with country `"Australia"` or `"Austria"`
- **THEN** the country matcher does not match `"us"` as a substring and does not apply US composition rules

#### Scenario: 10 Cents coin not misclassified as copper cent
- **WHEN** deterministic enrichment runs for a US coin with denomination `"10 Cents"` or `"25 Cents"`
- **THEN** it matches dime/quarter silver rules rather than falling through to `"cent"` (95% copper)

#### Scenario: Krugerrand capsule and mint security matching
- **WHEN** `recommend_storage_fit` is called for a `32.77 mm` Krugerrand or `MINT_SECURITY_FEATURES` is queried for `ROYAL_MINT_UK`
- **THEN** `H32.7` matches `32.77 mm` and all 5 mint security entries are reachable

### Requirement: Structured die-variety and mint-error attribution fields
The system SHALL persist structured variety and error attribution fields on coin items (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`) alongside optional diagnostic notes and reference links, preserving user edits against appraisal overwrites.

#### Scenario: Attributing a Morgan Dollar VAM and Cherrypicker FS number
- **WHEN** a user enters `vam_number = "VAM-14A"` and `fs_number = "FS-101"` on a Morgan Dollar
- **THEN** the system persists both attribution fields, displays them in the Numismatic Specs panel, and preserves them on subsequent appraisals

### Requirement: Local static reference is a first-class spec enrichment source
The system SHALL merge specs from a confident local static reference match (including transition-year metal resolution) into `CollectionItem` specification fields during create/update hydration and appraisal, with provenance distinct from `USER`, `AI`, `PCGS`, and `NUMISTA`, without overwriting USER fields.

#### Scenario: Appraisal fills diameter from static match when Numista absent
- **WHEN** appraisal runs for a coin with empty `diameter_mm`, no Numista/PCGS specs, and a confident static match that includes diameter
- **THEN** `diameter_mm` is set from the static match and provenance records the static source

#### Scenario: Transition-year composition written to the item
- **WHEN** enrichment resolves a US transition-year alloy (for example 1964 quarter silver) via local rules
- **THEN** empty `composition` (and related fine-metal fields when applicable) are persisted on the item rather than left only on a transient match blob

### Requirement: Variety and error attributions participate in enrichment display and merge
The system SHALL treat structured variety/error fields (`vam_number`, `fs_number`, `breen_number`, `overton_number`, `snow_number`, `error_type`, and free-text `variety`) as part of the thorough numismatic record: accept them on item read/write paths used by collectors, preserve USER values, and allow hydration to suggest or fill empty attributions from local variety candidates when unambiguous.

#### Scenario: Unambiguous famous error attribution hydrated
- **WHEN** an item matches a single cataloged famous error (for example 1955 DDO Lincoln) and `error_type` / variety fields are empty
- **THEN** hydration may set the corresponding attribution fields with static provenance

#### Scenario: Ambiguous VAM candidates do not overwrite empty variety with a guess
- **WHEN** a date/mint has multiple major VAM candidates and no single variety is confirmed
- **THEN** the system does not invent a single `vam_number` on the item; it may expose candidates for user selection without marking a false attribution

### Requirement: Cardboard and plastic 2x2 flip classification and PVC preservation alerts
The system SHALL distinguish cardboard 2x2 flips (by window diameter and frame size) from plastic 2x2 flips (archival Mylar/PET vs. soft PVC/vinyl) and surface a non-blocking PVC-damage preservation alert when soft PVC housing is detected.

#### Scenario: Recommending cardboard 2x2 window size for a coin
- **WHEN** `recommend_storage_fit` is called for a coin with `diameter_mm` (e.g., 24.26 mm quarter or 38.1 mm Morgan Dollar)
- **THEN** the response includes the matching cardboard 2x2 window aperture size (`25 mm` or `38.1 mm` / `40 mm`) and archival binder/box fit

#### Scenario: Detecting a soft PVC plastic 2x2 flip
- **WHEN** an item's holder metadata or Vision/OCR classification indicates a soft PVC/vinyl 2x2 flip
- **THEN** the item records `holder_material="PVC"` and `pvc_risk=True`, and both web and mobile item detail views display a non-blocking preservation alert recommending Mylar/Saflip or capsule re-housing

#### Scenario: Distinguishing archival Mylar 2x2 flips
- **WHEN** an item is housed in a stiff archival Mylar/PET flip (e.g., Saflip)
- **THEN** the system records `holder_material="MYLAR"` with `pvc_risk=False` and does not trigger a PVC preservation warning

### Requirement: Thickness-aware coin capsule and multi-brand storage recommendations
The system SHALL recommend coin capsules using both `diameter_mm` and `thickness_mm` across Air-Tite (including 2 oz–1 kg deep-well/oversized), Lighthouse `CAPS`, `Quadrum`, and `Intercept` systems, including capsule outer-diameter tube compatibility.

#### Scenario: High-relief or 2 oz thick silver coin capsule fit
- **WHEN** `recommend_storage_fit` receives `diameter_mm=38.6` and `thickness_mm=6.0` (e.g., 2 oz Queen's Beast)
- **THEN** it recommends a deep-well/high-relief capsule rather than a standard 1 oz thin capsule and includes compatible Lighthouse `CAPS` and `Quadrum` sizes

#### Scenario: Capsule outer-diameter tube compatibility
- **WHEN** an Air-Tite ring or direct-fit capsule is recommended
- **THEN** the response includes the Air-Tite storage tube family (`A`, `T`, `H`, or `I`) matching the capsule's outer diameter

### Requirement: Rectangular and square bar capsules and bar holders
The system SHALL support `category="BAR"` in `recommend_storage_fit`, returning exact bar capsule models (1 g–100 oz rectangular and Geiger square) and bar holder classifications (assay cards, CombiBar sheets, bar tubes, stacker/loaf pouches).

#### Scenario: Standard 1 oz and 10 oz silver bar capsule fit
- **WHEN** `recommend_storage_fit` is called with `category="BAR"` and dimensions or weight for a 1 oz minted bar or 10 oz minted bar
- **THEN** it returns the matching rectangular bar capsule dimensions and rejects standard 10 oz minted capsules for thick poured/stacker loaves

#### Scenario: Sealed assay card and Geiger square bar handling
- **WHEN** `recommend_storage_fit` or item enrichment processes a sealed CertiPAMP/CertiCard assay bar or Geiger square bar
- **THEN** it recommends assay-card sleeves/boxes or Geiger square capsules and flags the item as sealed in assay to preserve resale premium

### Requirement: Complete grading slab dimensions, generations, and Details semantics
The system SHALL maintain dimensions, generation patterns, and label semantics for all supported coin, banknote, and card slabs—including `CACG`, `ANACS` (Soapbox and modern), `ICG`, `PCGS Banknote`, `HGA`, `CSG`, oversized/thick slabs, Sample Slabs, and `Details`/`Genuine` non-numeric grades.

#### Scenario: Non-numeric Details or Genuine slab valuation guard
- **WHEN** a slabbed item carries a `Details`, `Cleaned`, `Questionable Color`, `Environmental Damage`, or `Genuine` designation
- **THEN** the system records the non-numeric/details status separately from straight-grade numeric tiers and prevents straight-grade MS/PF price-guide premiums from being applied

#### Scenario: Vintage Soapbox and oversized slab lookup
- **WHEN** `GRADED_SLAB_DIMENSIONS` or `detect_slab_generation` is queried for `ANACS` Soapbox, `CACG`, or a 5 oz ATB oversized slab
- **THEN** the system returns the corresponding dimensions, era, and collector-generation metadata

### Requirement: Attribution enrichment preserves Sheldon, CONECA, and PMD classifications
Static enrichment and grading-variety patch endpoints SHALL populate `sheldon_number`, `coneca_number`, `error_classification`, `pmd_type`, and `attribution_status` when deterministically known, SHALL normalize all catalog codes, and SHALL never overwrite a `USER`-locked attribution or `PMD_RULED_OUT` status.

#### Scenario: Auto-enrichment respects user PMD ruling
- **WHEN** a user has ruled out a coin's doubling as `MACHINE_DOUBLING` (`attribution_status = PMD_RULED_OUT`, `USER` provenance) and workspace re-hydration runs
- **THEN** the item retains `PMD_RULED_OUT`, `MACHINE_DOUBLING`, and empty `fs_number`
