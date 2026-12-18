# Spec Delta: Numismatic Specs Enrichment

## ADDED Requirements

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
