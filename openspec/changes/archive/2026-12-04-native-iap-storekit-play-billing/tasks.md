# Tasks

- [x] 1. Add `expo-iap` (or chosen billing library) and Expo config for iOS/Android store capabilities
- [x] 2. Create mobile IAP service: fetch products, purchase, restore; map to `com.stackerstash.*.monthly`
- [x] 3. Wire Settings Upgrade + Restore to real store APIs + `api.verifyIapPurchase`, then refresh billing/profile
- [x] 4. Update Settings tests (no more restore-only refetch stub); cover purchase/restore/error paths
- [x] 5. Backend Apple JWS / Play Developer verification — deferred (keep existing verify path; secrets optional)
- [x] 6. ASN v2 / Play RTDN entitlement updates — deferred (receive stubs remain; client verify covers post-purchase UX)
- [x] 7. Document App Store Connect / Play Console product setup and sandbox test checklist in mobile README
