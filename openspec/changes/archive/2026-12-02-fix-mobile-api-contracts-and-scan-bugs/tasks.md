## 1. API Contract, Enum & Portfolio/BYOK Alignment
- [x] 1.1 Align `PortfolioScreen` with backend `PortfolioSummary` spot/P&L/allocation contract and fix `SettingsScreen` BYOK `gemini` casing and supported providers list.
- [x] 1.2 Update `VaultHomeScreen` and `api.getItems` from `search` to `q` with 300ms debounce, `AbortSignal`, pagination (`useInfiniteQuery`), and `isError` retry UI.
- [x] 1.3 Replace `CURRENCY`/`BULLION` with canonical `PAPER`/`BAR`/`ROUND`/`SLAB`/`CARD`/`COIN`/`FLIPPER`/`OTHER` and all 13 grading services across `IntakeReviewScreen`, `VaultHomeScreen`, and `FilterModal`; unify category state and fix `shapeHint`.
- [x] 1.4 Fix `VaultHomeScreen` Raw/Graded filter and `"NONE"` slab badge using `item.is_graded` / `grading_service !== 'NONE'`, fix year regex and value sorting, and hide `$0.00` Melt Value when `metal_type === 'NONE'`.
- [x] 1.5 Update `IntakeReviewScreen` to send `market_value_unit` with `auto_appraise: false`, trigger `api.appraiseItem` once after photo upload, add Metal Type picker (`'NONE'` default), track `{ obverseUploaded, reverseUploaded, metadataDirty }` + `dirtyFields`, and call `navigation.popToTop()` after save.

## 2. Camera Capture, `normalizeImage` & Storage Security
- [x] 2.1 Remove `'mock_photo_uri.jpg'` fallback from `GuidedScanScreen` and replace blind timer "stability" auto-snap with real sensor/subject gating or honest countdown labeling; stop `Animated.loop` on blur/unmount and guard `requestPermission` with `hasAutoRequestedRef`.
- [x] 2.2 Fix `normalizeImage` in `GuidedScanScreen` to avoid upscaling `<1600px` images, cap longest edge at `1600px` for portrait photos, and fail closed on error so raw EXIF GPS is never uploaded.
- [x] 2.3 Add `expo-file-system` `tempFileRegistry` to delete ephemeral camera/crop/CSV files on completion, reset, or `logout()`, add `openSafeExternalUrl` + `https:`-only `resolveMediaUrl`, and scope React Query keys by `currentWorkspace?.id` with `queryClient.clear()` on switch/logout.
