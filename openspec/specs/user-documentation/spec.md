# user-documentation Specification

## Purpose
Defines end-user onboarding documentation, migration how-tos, and operator setup guides maintained alongside Stacker Stash releases.

## Requirements

### Requirement: Comprehensive User Guide and Migration How-Tos
The customer-facing how-tos SHALL be the help center at `https://stackerstash.com/docs`. The repository SHALL keep `docs/USER_GUIDE.md` as the developer copy of vault creation, Live Spot pricing, Vision AI scanning, CSV migration from CoinSnap/Numista/PCGS/NGC, container organization, BYOK settings, and Django Admin setup. The top of that file SHALL point readers who want the customer guide to `https://stackerstash.com/docs`.

#### Scenario: User looks up CoinSnap migration steps
- **WHEN** a developer opens `docs/USER_GUIDE.md`
- **THEN** they find step-by-step instructions for exporting a CSV from CoinSnap, Numista, PCGS/NGC, or spreadsheets and importing it via the Stacker Stash Migration Wizard

#### Scenario: Customer is sent to the website guide
- **WHEN** a reader opens `docs/USER_GUIDE.md`
- **THEN** the top of the file links to `https://stackerstash.com/docs` as the customer help center

### Requirement: Repository README Quickstart and Feature Overview
The repository root `README.md` SHALL document Stacker Stash's key features, architecture, Docker Compose and local development setup, test commands, OpenSpec workflow, and link to `docs/USER_GUIDE.md`.

#### Scenario: Developer or self-hoster inspects README
- **WHEN** a user visits the repository landing page (`README.md`)
- **THEN** they see an accurate feature summary, quickstart commands, verification commands, and a direct link to the User Guide

### Requirement: Accurate Stacker Stash documentation across README, USER_GUIDE, and mobile README
The system SHALL synchronize `README.md`, `docs/USER_GUIDE.md`, and `mobile/README.md` with `/super-admin/` vs `/admin`, valid TOC anchors, `https://stackerstash.com` mobile API URL, Trading Cards, Goldbacks, Local-First OCR, all 20 BYOK providers, Billing/Shared Vaults, and unified `Stacker Stash` branding.

#### Scenario: Documentation matches live routes, features, and links
- **WHEN** a user or operator follows `README.md`, `docs/USER_GUIDE.md`, or `mobile/README.md`
- **THEN** Django Admin links point to `/super-admin/`, Global Admin links point to `/admin`, TOC anchor #6 resolves, mobile API URL points to `https://stackerstash.com`, and all 20 BYOK providers and card/Goldback/mobile features are documented

#### Scenario: Product name is singular in user-facing docs
- **WHEN** a reader opens the README, user guide, or mobile README
- **THEN** the product is named `Stacker Stash`, and the user guide mobile section anchor is `#10-stacker-stash-mobile-app`

### Requirement: Help explains metal weight and reports
The customer help center SHALL explain that gold, silver, platinum, palladium, and copper items need a weight, that ordinary paper does not, and that Goldbacks and Silverbacks do. It SHALL explain how to open Reports and that the good-time-to-sell page compares the vault with the user's cost and the live market and is not a sell instruction.

#### Scenario: Reader searches for weight
- **WHEN** a reader searches help for weight
- **THEN** an article explains which items need a metal weight and which do not

#### Scenario: Reader searches for reports
- **WHEN** a reader searches help for sell
- **THEN** an article explains the good-time-to-sell comparison and that it is not a sell instruction
