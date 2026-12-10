# Proposal

## Why

The same PCGS or PSA cert is looked up once per vault. The cert number, grade, and coin identity are public facts. The current cache also stores the BYOK price-guide value and the raw provider body, and the spec correctly forbids another vault from reading that payload. Splitting the two lets a second vault skip a duplicate identity lookup without seeing another customer's price guide.

## What Changes

- Keep a per-vault cert cache for licensed fields: `market_value`, raw provider JSON, and any Numista or other free-text query cache. Vault B cannot read Vault A's copy.
- Add a deployment-wide identity cache keyed only by grading service and cert number. It may store grade, designation, year, denomination, series or title, mint mark, and catalog number. It must not store price, raw JSON, workspace id, item id, user id, or photos.
- A vault may read the shared identity row even when it has no BYOK token. It gets a market value only from its own vault cache or from its own token's live call.
- Shared rows are written only after a successful structured lookup, with a 30-day TTL, and the writer vault is not recorded.
- Numista query caches stay vault-scoped. Failed lookups and verification-URL-only results are not written to the shared cache.
- Collection items, photos, and valuations stay vault-private. Two vaults may catalog the same cert number as two items.

Assumption: PCGS `GetCoinFactsByCertNo` and the PSA cert response are the sources. Fields not in the allow-list are dropped before the shared write. This does not scrape public cert pages.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `server-reference-cache`: Split shared public cert identity from per-vault BYOK price and Numista caches.
- `vision-identification`: Cert cache reads consult the shared identity facts and the vault-scoped price payload separately.
- `identity-tenancy`: State that shared cert identity is not a vault item, and another vault's valuations stay hidden.

## Impact

- `CertLookupCache` or a sibling table, plus `lookup_cert_cache` / `store_cert_cache` in `backend/apps/vision/cache.py`.
- `lookup_pcgs_cert` and `lookup_psa_cert` write identity and price on different paths.
- Redis keys for the shared row use a fixed `public` scope, never another workspace id.
