# Proposal

## Why
The Stripe billing lifecycle, tier quota enforcement, and dedicated-server provisioning workflows contain critical financial, concurrency, and state-integrity vulnerabilities:
1. **Webhook Idempotency, Ordering & Payment Bypass (`P1-SEC-05`, `P1-SEC-19`, `P1-PROD-06`, `P1-PERF-02`)**: `POST /api/v1/billing/webhook` (`backend/apps/accounts/billing_api.py:258-353`) has no `event.id` deduplication, no `event.created` ordering guard, no `select_for_update()` row lock, no `payment_status in {"paid", "no_payment_required"}` check, fails open to `ACTIVE` on `"paused"` or unknown statuses, clobbers newer subscriptions on old `deleted` events, ignores `invoice.payment_failed`/`charge.dispute.created`/`customer.deleted`/`async_payment_*`, mutates global `stripe.api_key`, and lacks indexes on `stripe_customer_id`/`stripe_subscription_id`.
2. **Orphaned Subscriptions on Account Deletion (`P1-ENT-01`)**: `DELETE /api/v1/auth/me` (`backend/apps/accounts/api.py:388-416`) cascades and deletes `AccountSubscription` without canceling active Stripe subscriptions or decommissioning `DedicatedServerInstance`.
3. **Duplicate Subscriptions & `clear_override` Free `DEDICATED` Leak (`P1-ENT-02`)**: `/billing/checkout` (`billing_api.py:166-213`) allows creating duplicate concurrent Stripe subscriptions and lacks a customer-creation lock/idempotency key, while `clear_override=True` (`admin_api.py:364-370`) flips `source` back to `STRIPE` without re-syncing Stripe state, permanently leaking free `DEDICATED` access.
4. **Dedicated Server Provisioning Flaws (`P1-ENT-03`)**: `/billing/checkout` (`billing_api.py:189-191`) creates `DedicatedServerInstance(REQUESTED)` before payment; canceled `DEDICATED` subscriptions never transition instances to `SUSPENDED`; `requested_subdomain` and `dedicated_url` lack DNS-label/reserved-name/HTTPS-domain validation.
5. **Quota TOCTOU Races (`P1-SEC-14`, `P2-SEC-03`)**: `assert_can_create_vault`, `assert_can_add_active_items` (`accounts/models.py:542-627`), `delete_workspace` (`accounts/api.py:552-601`), and catalog item/CSV import mutations (`catalog/api.py`, `catalog/importer.py`) check counts without `@transaction.atomic` + `select_for_update()` owner locks.

## What Changes
- Add `StripeWebhookEvent` (`event_id` unique) and `last_stripe_event_created` + partial unique indexes on `AccountSubscription` (`stripe_customer_id`, `stripe_subscription_id`).
- Refactor `billing_api.py` to use `stripe.StripeClient`, `@transaction.atomic` + `select_for_update()`, `event.id` deduplication, monotonic `event.created` guard, `payment_status` verification, fail-closed status mapping (`PAUSED`, `PAST_DUE`, `INCOMPLETE`), stale `stripe_subscription_id` protection, and full handling for `async_payment_*`, `invoice.payment_failed`, `charge.dispute.created`, and `customer.deleted`.
- Cancel active Stripe subscriptions (failing with `503` on Stripe error) and flag `DedicatedServerInstance` teardown in `DELETE /api/v1/auth/me`, moving physical media cleanup to `transaction.on_commit`.
- Prevent duplicate subscriptions in `/billing/checkout` (with `idempotency_key` on `Customer.create`), track Stripe-shadow fields during `ADMIN_OVERRIDE`, and live-sync from Stripe on `clear_override=True`.
- Defer `DedicatedServerInstance` creation until paid webhook confirmation, enforce RFC 1035 subdomain + reserved-word + uniqueness validation and `https://` `DEDICATED_HOST_BASE_DOMAIN` validation on `dedicated_url`, auto-suspend on downgrade/cancellation, and expose `subscription_tier`/`subscription_status` in `AdminDedicatedInstanceOut`.
- Acquire `User.objects.select_for_update()` inside `@transaction.atomic` across all vault and active-item quota checks and `delete_workspace`.

## Capabilities
- `tiered-access-and-billing` [MODIFIED]: Enforce idempotent/ordered Stripe webhook processing, subscription cancellation on account deletion, override sync integrity, atomic `select_for_update` quota locks, and paid-only dedicated server provisioning.

## Impact
- **Backend Modules:** `backend/apps/accounts/models.py`, `backend/apps/accounts/billing_api.py`, `backend/apps/accounts/api.py`, `backend/apps/accounts/admin_api.py`, `backend/apps/catalog/api.py`, `backend/apps/catalog/importer.py`, `backend/apps/accounts/migrations/`.
- **Tests:** Concurrency/race tests for vault/item quotas and `delete_workspace`, out-of-order/duplicate/unpaid/paused Stripe webhook tests, `clear_override` sync tests, and `DELETE /auth/me` Stripe cancellation tests.
