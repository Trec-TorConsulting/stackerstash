# Tasks

## 1. Multi-currency FX & Liquidation Bid backend

- [x] 1.1 Add `FxRateSnapshot` model and Celery periodic task fetching 15+ FX rates (`USD`, `CAD`, `EUR`, `GBP`, `AUD`, `CHF`, `JPY`, `SGD`, `MXN`, `NZD`, `HKD`, `NOK`, `SEK`, `INR`, `ZAR`) with Redis cache and fallback
- [x] 1.2 Add `GET /api/v1/valuation/fx` endpoint and extend `/api/v1/valuation/summary` and item serializers to accept `currency` and `valuation_mode=RETAIL|LIQUIDATION`
- [x] 1.3 Add workspace-level and per-item configurable buyback spread fields for `LIQUIDATION` bid calculation; verify unit tests for retail vs. liquidation math

## 2. Constitutional / Junk Silver calculator

- [x] 2.1 Add shared constitutional silver conversion constants (`0.715`, `0.7234`, `0.295`, `0.05626`, `0.60`) and backend preset endpoint/support
- [x] 2.2 Build Frontend Junk Silver FV Quick Calculator modal/drawer and intake preset with live `X × Face` multiplier; verify calculation unit tests

## 3. Spot & GSR Alerts engine

- [x] 3.1 Add `AlertRule`, `PushSubscription`, and `AlertDeliveryLog` models with migrations
- [x] 3.2 Implement CRUD endpoints `/api/v1/alerts/rules` and `/api/v1/alerts/push-subscribe` with SSRF URL validation on webhook targets and Free-tier (2 rules) quota enforcement
- [x] 3.3 Hook alert evaluator into Celery spot refresh task with `CROSSES_ABOVE`/`CROSSES_BELOW` edge detection and `cooldown_minutes` suppression; verify pytest suite for triggers and cooldowns
- [x] 3.4 Implement Web Push (VAPID), Email, and Webhook dispatchers with delivery logging

## 4. Frontend UI & verification

- [x] 4.1 Add Dashboard currency selector and `Retail` / `Liquidation Bid` toggle pill persisting preference per vault
- [x] 4.2 Add Alerts management page/panel and PWA Service Worker `push` + `notificationclick` listeners
- [x] 4.3 Run backend pytest and frontend vitest/build checks
