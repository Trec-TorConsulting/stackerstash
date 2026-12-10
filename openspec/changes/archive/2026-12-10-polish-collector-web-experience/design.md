# Design

## Context

See proposal.md. The dashboard is `frontend/src/pages/DashboardPage.tsx`. Presets already exist in `backend/apps/catalog/presets.py` and `GET /catalog/items/presets`, and they omit Maple, 10 oz bar, $10 face 90% silver, 1/10 oz Gold Eagle, and Goldback. Stripe Checkout is `POST /api/v1/billing/checkout`. Email verification already blocks billing. The document is hardcoded `class="dark"`. `ScanAddPage.tsx`, `ItemDetailPage.tsx`, and `CollectionPage.tsx` are large and use raw `slate` colors.

## Goals / Non-Goals

**Goals:**

- Checklist, sample set, command palette, theme, presets, feedback, changelog, and post-verify Checkout.
- Keep scan, item detail, and collection behavior the same aside from theme classes and the new preset entry points.

**Non-Goals:**

- Rewriting those three pages into a new architecture beyond extracting the sections the theme edit has to touch.
- Native theme or native command palette.
- A feedback inbox UI for operators beyond Django admin registration of the model.

## Decisions

1. **Checklist state is server-side.** `User.onboarding_dismissed_at`. Steps are derived: item count, whether an import job exists for the vault, whether any vision BYOK credential exists. No extra client-only source of truth.
2. **Samples are real items with a flag.** `CollectionItem.is_sample`. The insert endpoint runs only inside a transaction after locking the vault and rechecking that the item count is zero. Titles are a fixed list in `catalog/samples.py`. Delete-samples deletes `is_sample=true` only.
3. **Palette searches the existing item list API.** Debounced `q` against the active vault, plus a static list of `Layout` destinations filtered by the same role and tier rules the sidebar uses. No new search index.
4. **Theme is a class on `html` set by a tiny inline script in `index.html`.** Values `light`, `dark`, and `system`. Tailwind v4 custom variant `light:` mirrors `dark:`. Shared surfaces move to semantic utilities (`bg-canvas`, `text-primary`, `border-line`) defined once in `index.css`. Pages that are not migrated in this change keep their dark classes and still look correct in dark mode; light mode is required for marketing, auth, the app shell, dashboard, vault, scan, item detail, and settings. The other signed-in pages get the semantic tokens in the same pass if they are reachable from the shell without looking broken; the task list names them.
5. **Checkout query is stored on the user.** `pending_checkout_tier` is set at registration from the allow-listed plan query and cleared when Checkout is created or the user dismisses it. That survives the email-verification round trip better than a query string alone. The client still handles `?plan=` if the field is empty. Checkout is monthly. Annual can be changed later in Settings.
6. **Feedback model in `accounts`.** `ProductFeedback` with user, route, message (max 4000), created_at. Admin list-only. Email is best-effort after commit and must not fail the request if Resend errors.
7. **What's New is `frontend/src/content/whatsNew.ts`.** Keyed by a version string. Dismissal key `stackerstash.whatsnew.<version>` in `localStorage`.

## Risks / Trade-offs

- [Light theme contrast regressions] → Check the shell, auth, and dashboard in both themes during apply. A small contrast helper test is not a substitute for looking at the pages; the tasks include the browser pass the repo rules already require for UI work.
- [Sample items consume Free quota] → The sample set stays at or under 10 items so a Free vault of 100 is not surprised. The confirm copy says they count as items.
- [Pending checkout surprises a collaborator invite signup] → Only the plan query on the user's own registration sets the field.

## Migration Plan

Nullable columns. Existing users do not see the checklist if they already have items; if they have zero items they see it until dismiss. Theme default system matches the current dark OS preference for people who never chose. Rollback leaves the new columns unused.

## Open Questions

None. Sample size, monthly Checkout, and the theme default are fixed above.
