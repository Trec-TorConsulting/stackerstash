# Spec Delta

## ADDED Requirements

### Requirement: Tabbed Item Detail layout and overflow action menu
The PWA Item Detail view SHALL organize item information into clean, scannable sections or tabs (Overview & Valuation, Photos, Specs & Grading, History & Actions) and group secondary actions (syndication export, acoustic ping, duplicate, cert lookup) into a single overflow More Actions menu while keeping Edit, Re-appraise, and Delete directly accessible.

#### Scenario: Viewing Item Detail with overflow actions
- **WHEN** an authenticated editor opens an item's detail page
- **THEN** the primary valuation, photos, and core edit/re-appraise controls are immediately visible without vertical button clutter, and secondary tools are accessible from the More Actions menu.

#### Scenario: Switching Item Detail tabs on mobile
- **WHEN** a user taps a section tab such as Specs & Grading on a mobile viewport
- **THEN** only that section's details are emphasized without losing unsaved edits or scroll context.

### Requirement: Streamlined Collection Vault toolbar and filter sheet
The PWA Collection Vault page SHALL present a single search input, a Filter trigger opening a dedicated Filter Sheet/Modal, a single primary Scan / Add action, and a contextual Bulk Actions bar that appears only when one or more items are selected.

#### Scenario: Filtering items via Filter Sheet
- **WHEN** a user clicks the Filter control on Collection Vault
- **THEN** category, metal, container, grading, and sort filters appear in a dedicated Filter Sheet with active filter count badges and a one-tap Clear Filters action.

#### Scenario: Selecting items for bulk actions
- **WHEN** a user selects one or more items in Collection Vault
- **THEN** a contextual Bulk Actions bar appears with Move, Export, and Delete actions, and disappears when selection is cleared.

### Requirement: Simplified PWA navigation and Tools hub
The PWA navigation shell SHALL keep everyday primary destinations (Portfolio, Vault, Scan / Add, Alerts, Settings) prominent in the sidebar and mobile bottom bar, while consolidating secondary workflows (Tax Center, Insurance, Submissions, Verify Lab, Deal Finder, Reports, Containers, Albums, Want-List) under a collapsible Tools / More hub without breaking direct route URLs.

#### Scenario: Accessing secondary tools from the Tools hub
- **WHEN** a user opens the Tools / More hub on mobile or desktop
- **THEN** secondary workflows are presented as clean categorized links and all existing direct routes remain reachable.

### Requirement: Clear Portfolio Dashboard hierarchy and loading states
The PWA Portfolio Dashboard SHALL present an uncluttered above-the-fold hierarchy consisting of Total Portfolio Value with Gain/Loss, Metal Breakdown, Portfolio History Chart, and Top Holdings / Recent Activity, using consistent skeleton placeholders while loading.

#### Scenario: Loading the Portfolio Dashboard
- **WHEN** the Portfolio Dashboard is fetching summary or history data
- **THEN** structured skeleton cards render in place of raw spinners and transition smoothly to populated metrics once loaded.
