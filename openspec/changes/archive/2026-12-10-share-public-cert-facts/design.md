# Design

## Context

See proposal.md. `CertLookupCache` is unique on `(workspace, grading_service, cert_number)` and stores the whole provider payload, including PCGS `PriceGuideValue` and the raw JSON. Numista reuses that table with a SHA-256 query key. `lookup_cert_cache` returns nothing when `workspace` is null. Identity tenancy isolates items, photos, and valuations, and explicitly allows two vaults to catalog the same cert number.

## Goals / Non-Goals

**Goals:**

- Let any vault read public identity facts for a cert another vault already resolved.
- Keep prices, raw bodies, and Numista rows inside the vault that fetched them.

**Non-Goals:**

- Scraping public cert HTML.
- Sharing AI appraisal text or photos.
- Changing Numista cache keys.

## Decisions

1. **Sibling table.** `PublicCertIdentity` with unique `(grading_service, cert_number)`, nullable `workspace` omitted on purpose, columns for the allow-list only, and `expires_at` of 30 days. Alternative: a null workspace on `CertLookupCache`. Rejected because that table's payload is the licensed blob and a null workspace would be easy to query by mistake.
2. **Allow-list.** `grade`, `designation`, `year`, `denomination`, `title`, `mint_mark`, `catalog_numbers`. Drop every other key before insert. Do not store the raw response "just in case."
3. **Write.** After a successful PCGS or PSA parse that produced a grade and at least one other allow-listed fact. Do not write on HTTP errors, empty bodies, or verification-URL-only results. The insert does not record `workspace_id`.
4. **Read.** `lookup_cert_cache` still requires a workspace and still returns that workspace's price payload. Identification and appraisal merge shared identity underneath: vault price wins on overlap; shared identity fills grade and title when the vault row is missing. A caller asking for market value gets it only from the vault row.
5. **Redis.** Shared key `vision:certidentity:{service}:{digest}` with no workspace id. Vault key stays `vision:certcache:{workspace_id}:...`. Never put the vault payload in the shared key.
6. **Numista.** Unchanged. Its key is a query hash, not a cert number, and it stays in the vault table.

## Risks / Trade-offs

- [A provider field with account metadata sneaks into the title] → Only the named allow-list is copied, after string length caps already used for specs. Tests assert the shared row has no `market_value` and no `raw`.
- [Stale grade after a regrade] → 30-day TTL. A vault with its own token refreshes its vault row immediately; the shared row updates on the next successful parse.
- [Two vaults race the insert] → `update_or_create` on the service and cert number. Last structured fact wins. No workspace is stored either way.

## Migration Plan

One migration adds the table. Existing vault rows are not copied, so the first lookup after deploy still hits the provider and then fills the shared row. Rollback drops the table. Vault caches keep working.

## Open Questions

None.
