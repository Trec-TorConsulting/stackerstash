# Spec Delta

## ADDED Requirements

### Requirement: User-level experience_mode preference synced across devices
`User` SHALL persist `experience_mode` (`BEGINNER` | `ADVANCED` | `DEALER`, default `BEGINNER`, indexed), exposed in auth/bootstrap payloads and editable via `GET/PATCH /api/v1/accounts/me` so the user's progressive-disclosure mode syncs across vaults, Web PWA, iOS, and Android.

#### Scenario: User updates experience_mode from settings or header toggle
- **WHEN** an authenticated user sends `PATCH /api/v1/accounts/me` with `{"experience_mode": "ADVANCED"}`
- **THEN** the server validates the enum, persists it on `User`, and returns `"experience_mode": "ADVANCED"` on subsequent `/me` and auth bootstrap calls
