# Tasks

- [ ] Add `StripeWebhookEvent` model, `AccountSubscription.last_stripe_event_created`, `Status.PAUSED`, and partial unique indexes on `stripe_customer_id` and `stripe_subscription_id` in `backend/apps/accounts/models.py` with migrations.
- [ ] Refactor `backend/apps/accounts/billing_api.py` to use `stripe.StripeClient`, `@transaction.atomic` + `select_for_update`, `event.id` deduplication, monotonic `event.created` guard, `payment_status` verification, fail-closed status mapping, and handlers for `async_payment_*`, `invoice.payment_failed`, `charge.dispute.created`, and `customer.deleted`.
- [ ] Guard `POST /api/v1/billing/checkout` against duplicate active subscriptions and customer-creation races (`idempotency_key`), and update `clear_override` in `backend/apps/accounts/admin_api.py` to live-sync from Stripe.
- [ ] Update `DELETE /api/v1/auth/me` in `backend/apps/accounts/api.py` to cancel active Stripe subscriptions (failing with 503 on error), flag dedicated instances for teardown, and run media deletion in `transaction.on_commit`.
- [ ] Move `DedicatedServerInstance` creation from `/billing/checkout` to paid webhook confirmation, validate `requested_subdomain` (RFC 1035, reserved list, unique) and `dedicated_url` (`https://`, `DEDICATED_HOST_BASE_DOMAIN`, `<=200`), auto-suspend on downgrade, and add `subscription_tier`/`subscription_status` to `AdminDedicatedInstanceOut`.
- [ ] Enforce `@transaction.atomic` + `User.objects.select_for_update()` across `assert_can_create_vault`, `assert_can_add_active_items`, `delete_workspace`, `create_item`, `update_item`, `duplicate_item`, `bulk_update_items`, `import_items_csv`, and `import_mapped_csv`.
- [ ] Add billing, webhook, dedicated-server, and concurrent quota-lock tests and verify `100%` coverage.
