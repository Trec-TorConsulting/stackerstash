# Tasks

## 1. Insurance policy & Estate contact models

- [ ] 1.1 Add `InsurancePolicyProfile` and `EstateContactSheet` models with migrations and carrier preset defaults (`COLLECT_INSURE`, `HUGH_WOOD_ANA`, `CHUBB`, `HOMEOWNERS_RIDER`)
- [ ] 1.2 Implement `GET/PUT /api/v1/reports/insurance-profile` and `GET/PUT /api/v1/reports/estate-contacts` endpoints with coverage-gap & scheduling-flag computation

## 2. PDF & ZIP packet builders

- [ ] 2.1 Implement ReportLab PDF generator for `00_Schedule_Summary.pdf` and `Spouse_Executor_Liquidation_Guide.pdf` (Tier 1 Bullion vs. Tier 2 Numismatics + QR spot links)
- [ ] 2.2 Implement streaming `POST /api/v1/reports/insurance-packet` ZIP+PDF endpoint with path-safe photo/receipt bundling and `UNLIMITED`+ tier gate
- [ ] 2.3 Implement `POST /api/v1/reports/step-up-basis` (PDF + CSV) using historical `SpotPriceSnapshot`/`VaultValuationSnapshot` lookup; verify pytest suite for all 3 report types

## 3. Frontend Insurance & Estate Center

- [ ] 3.1 Build Insurance & Estate page/tab with carrier preset selector, scheduled-item compliance table, and coverage-gap warnings
- [ ] 3.2 Build Estate Contact Sheet editor, Step-Up Basis date picker, and download buttons for Insurance Packet and Executor Guide
- [ ] 3.3 Run backend pytest and frontend vitest/build checks
