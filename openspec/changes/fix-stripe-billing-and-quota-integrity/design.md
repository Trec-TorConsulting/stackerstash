# Design

## Architecture & Decisions
1. **Webhook Idempotency, Ordering & Locking (`backend/apps/accounts/models.py`, `billing_api.py`)**:
   - Add `StripeWebhookEvent(event_id=CharField(unique=True), event_type=CharField, stripe_created=DateTimeField, processed_at=DateTimeField)`. Inside `@transaction.atomic`, attempt `StripeWebhookEvent.objects.create(...)`; on `IntegrityError`, return `200 {"received": True, "duplicate": True}`.
   - Add `last_stripe_event_created` (`DateTimeField(null=True)`) and partial unique constraints (`uniq_nonempty_stripe_customer_id`, `uniq_nonempty_stripe_subscription_id`) on `AccountSubscription`.
   - Lock `AccountSubscription.objects.select_for_update()` on webhook processing; ignore stale events where `event_created < sub.last_stripe_event_created`.
   - In `checkout.session.completed`, activate only when `obj.get("payment_status") in {"paid", "no_payment_required"}`; handle `checkout.session.async_payment_succeeded`, `checkout.session.async_payment_failed`, `invoice.payment_failed`, `charge.dispute.created`, and `customer.deleted`.
   - Add `AccountSubscription.Status.PAUSED` and fail closed on unknown statuses (`INCOMPLETE` + `logger.error`). Guard `customer.subscription.deleted` with `obj.get("id") == sub.stripe_subscription_id`.
2. **`StripeClient`, Checkout Guards & Override Shadowing**:
   - Replace global `stripe.api_key` with `stripe.StripeClient(secret_key)` and wrap calls in `try/except stripe.StripeError` returning HTTP `502`/`503`.
   - In `create_checkout_session`, lock `AccountSubscription`, reject creating a second subscription if `stripe_subscription_id` is active (`ACTIVE`/`TRIALING`), and pass `idempotency_key=f"cust-create-{user.id}"` to `customers.create`.
   - Store `stripe_tier`, `stripe_status`, `stripe_price_id` separately from `ADMIN_OVERRIDE` and live-sync via `client.subscriptions.retrieve(...)` on `clear_override=True` (falling back to `FREE` if absent/canceled).
3. **Account Deletion & Dedicated Server Lifecycle**:
   - In `DELETE /auth/me` (`accounts/api.py:388-416`), cancel any active `sub.stripe_subscription_id` via `StripeClient` (`idempotency_key=f"cancel-del-{user.id}"`) before deleting the user (raising HTTP `503` on Stripe failure), flag `DedicatedServerInstance` for teardown, and wrap media file deletion in `transaction.on_commit`.
   - Remove `ensure_dedicated_instance` from `/billing/checkout`; pass `requested_subdomain` in Stripe metadata and create `DedicatedServerInstance` only in paid webhook handlers. Enforce RFC 1035 regex, reserved denylist, case-insensitive uniqueness on `requested_subdomain`, and `https://` + `DEDICATED_HOST_BASE_DOMAIN` + `<=200` chars on `dedicated_url`. Transition to `SUSPENDED` when effective tier drops below `DEDICATED`.
4. **Atomic Quota Locks**:
   - Wrap `assert_can_create_vault`, `assert_can_add_active_items`, `create_workspace`, `delete_workspace`, `create_item`, `update_item`, `duplicate_item`, `bulk_update_items`, `import_items_csv`, and `import_mapped_csv` in `@transaction.atomic` with `User.objects.select_for_update().get(pk=owner.pk)`.

## File-Level Plan
- `backend/apps/accounts/models.py`: Add `StripeWebhookEvent`, `last_stripe_event_created`, `Status.PAUSED`, partial unique indexes, `requested_subdomain` validation/uniqueness, and `select_for_update` in quota helpers.
- `backend/apps/accounts/billing_api.py`: Refactor to `StripeClient`, idempotent/ordered webhooks, new event handlers, checkout duplicate guard, and deferred `DedicatedServerInstance` creation.
- `backend/apps/accounts/api.py`: Cancel Stripe subscription + `transaction.on_commit` media delete in `delete_me`; `select_for_update` in `create_workspace`/`delete_workspace`.
- `backend/apps/accounts/admin_api.py`: Live Stripe sync on `clear_override`, `https://` `dedicated_url` validation, `subscription_tier`/`subscription_status` in `AdminDedicatedInstanceOut`.
- `backend/apps/catalog/api.py` & `backend/apps/catalog/importer.py`: Wrap quota-consuming item/CSV paths in `@transaction.atomic` with owner `select_for_update`.

## Risks & Mitigations
- **Stripe API outage during `DELETE /auth/me`**: Returning `503` prevents silent double-billing while keeping the user's account intact for retry.

## Verification Plan
- Integration tests with mocked `StripeClient` for duplicate/out-of-order/unpaid/paused webhooks, `clear_override` after cancellation, `DELETE /auth/me` Stripe cancellation + 503 failure, dedicated server suspension on downgrade, and multi-thread concurrency tests for vault/item quota locks.
