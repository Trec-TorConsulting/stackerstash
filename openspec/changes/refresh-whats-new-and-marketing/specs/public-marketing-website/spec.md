# Spec Delta

## ADDED Requirements

### Requirement: Marketing describes current capture and vision capabilities
Public marketing pages (`/`, `/features`, and related catalog-driven sections) SHALL describe 2×2 flip coin capture/ID, graded-slab holder plus coin vault photos, and metered platform vision scans without BYOK. Copy SHALL NOT imply cloud identification requires BYOK only after those capabilities ship.

#### Scenario: Visitor reads capture and intake offerings
- **WHEN** a visitor inspects feature pillars or showcase copy on `/` or `/features`
- **THEN** the page mentions coin-in-2×2 capture/identification and graded-slab holder plus coin photo handling alongside existing reticle and slab language

#### Scenario: Visitor understands try-without-BYOK scans
- **WHEN** a visitor reads vision or AI identification copy on `/`, `/features`, or FAQ
- **THEN** the copy states that tiered platform scans are available without a personal vision key and that BYOK remains unlimited and separate from that allowance

### Requirement: Marketing copy stays current with shipped capabilities
When a release ships or materially changes a user-visible platform capability that public marketing already covers or should cover (asset classes, capture, vision, valuation, pricing allowances), the marketing catalog and rendered pages SHALL be updated in the same change so `/`, `/features`, and `/pricing` do not advertise stale or missing behavior.

#### Scenario: Shipped capability appears on marketing pages
- **WHEN** a change lands that adds or changes a collector-facing capability listed in the marketing feature or pricing surface
- **THEN** that change also updates `marketingCatalog` (or equivalent) and any page copy so the public site reflects the shipped behavior
