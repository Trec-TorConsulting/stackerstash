# Spec Delta

## MODIFIED Requirements

### Requirement: Skip Back option for single-sided photo upload intake
The system SHALL allow users uploading a single Front (Obverse) photo in the Scan & Add upload flow to skip adding a Back (Reverse) photo for Coins, Slabs, and Paper Notes, the categories whose Web upload flow requires a Back (Reverse) photo, unlocking AI identification and item saving without requiring a second photo.

#### Scenario: Prompt for Back photo with Skip Back action on single-sided upload
- **WHEN** a user uploads a single Front (Obverse) photo of a Coin, Slab, or Paper Note in the Web Scan & Add upload flow
- **THEN** the system displays an optional prompt to add a Back (Reverse) photo alongside an explicit **Skip Back** button rather than permanently blocking identification and saving

#### Scenario: Clicking Skip Back triggers identification and unlocks Save
- **WHEN** a user with only a Front (Obverse) photo staged on upload clicks **Skip Back**
- **THEN** the system clears the missing-back gate, triggers AI identification on the staged Front photo (when not already identifying), and enables saving the item with a single photo

#### Scenario: Other categories are not gated by a Back photo
- **WHEN** a user uploads a single photo of a card, bar, round, or other item in the Web Scan & Add upload flow
- **THEN** the system shows no Back (Reverse) prompt or Skip Back button, and **Identify with AI** is not blocked by a missing Back photo

#### Scenario: Adding a Back photo or clearing photos resets Skip Back state
- **WHEN** a user who clicked **Skip Back** later uploads a Back (Reverse) photo or removes all staged photos
- **THEN** the system clears the skip-back state so subsequent uploads follow normal two-sided prompting
