# Design: Vault-Based Album Suggestions

## 1. Backend (`engine.py` + `api.py`)
- Add `suggest_templates_for_workspace(workspace, limit=6)` in `backend/apps/registry/engine.py`:
  - Fetch active `CollectionItem`s in `workspace` (`is_sample=False`, `quantity__gt=0`, excluding `SOLD`/`DISPOSED`), grouped by `item_family(item)`.
  - Fetch existing `template_id`s from `UserAlbumSet.objects.filter(workspace=workspace, template__isnull=False)`.
  - Iterate `RegistryTemplate.objects.exclude(id__in=started_ids).prefetch_related("slots")`:
    - Check each slot against the family-filtered items using `slot_matches` (with template `category` injected if missing).
    - Enforce a 1:1 greedy assignment per item (`used_item_ids`) so 5 copies of the same date/mint only count as 1 matched slot (or 1 distinct slot).
    - Include templates where `matched_count >= 2` (or `matched_count >= 1` when `slot_count <= 5`).
  - Sort by `(-matched_count, -completion_pct, name.lower())` and return top `limit`.
- Expose `GET /api/v1/registry/templates/suggestions` (registered before `/templates/{template_id}`) in `backend/apps/registry/api.py`.

## 2. Web (`frontend/src/lib/api.ts`, `AlbumsPage.tsx`)
- Add `TemplateSuggestion` type and `api.listTemplateSuggestions()` calling `GET /registry/templates/suggestions`.
- Render a "Suggested for Your Vault" strip in `AlbumsPage` when `suggestions.length > 0 && canEdit`, with a **Start Album** button that invokes `createMutation.mutate({ name: s.name, template_id: s.template_id, auto_match: true })` and invalidates `["registry-template-suggestions", wsId]`.

## 3. Mobile (`mobile/src/services/parityApi.ts`, `parityScreens.tsx`)
- Add `listRegistryTemplateSuggestions` to `parityApi`.
- In `CreateAlbumForm`, fetch suggestions alongside `listRegistryTemplates` and render a "Suggested from Your Vault" horizontal/wrap row with `"X/Y in vault"` pills that create & auto-match the album in one tap.
