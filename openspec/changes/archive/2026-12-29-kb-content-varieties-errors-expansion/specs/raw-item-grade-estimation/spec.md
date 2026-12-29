# Spec Delta

## MODIFIED Requirements

### Requirement: Side-by-side Photograde comparison with high-point wear overlays
The system SHALL let collectors compare their captured obverse and reverse photos side-by-side against grade milestones from `AG-3` through `MS-63` in the system's standard notation using clean-room vector wear-progression plates, ANA-aligned high-point wear checklists, and an optional pluggable slot for public-domain, licensed or project-owned photos on both Web PWA and Native Mobile.

#### Scenario: Collector compares raw Morgan Dollar against Photograde milestones
- **WHEN** a user opens Photograde comparison on a raw Morgan Dollar
- **THEN** their obverse/reverse photo displays beside interactive `AG-3` through `MS-63` wear plates highlighting high-point areas (hair over ear, cotton leaves, eagle breast feathers) and selecting a milestone saves `photograde_user_grade` and updates `numeric_grade`

#### Scenario: Pluggable CC0 image slot renders attribution when configured
- **WHEN** a `(series, grade)` entry includes a verified public-domain, licensed or project-owned photo and attribution
- **THEN** the comparison slot displays that photo alongside its license/attribution credit; otherwise it falls back cleanly to the bundled vector plate offline
