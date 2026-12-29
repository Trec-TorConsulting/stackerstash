# Proposal: World silver, calendars, numerals and legends

## Why

World circulating coins are a handful of aggregate rows, composition rules exist only for the US and Canada, no non-Gregorian dates can be read, and country recognition relies on 18 mostly English aliases.

## What Changes

- Add circulating silver by denomination and era for six initial countries.
- Convert non-Gregorian dates and non-Western numerals deterministically.
- Index native-language legends to issuers.
- Apply these in identification on server and clients.

## Capabilities

### New Capabilities

- `world-coinage-reference`: World circulating coinage and reading foreign dates and legends

### Modified Capabilities

None.

## Impact

- `data/corpus/`, `catalog/reference_data/constants.py`, `catalog/auto_sort.py` (`COUNTRY_ALIASES`), `vision/ocr.py`, retrieval, client cascades.

## Dependencies

- Requires `kb-foundation-2-single-source-corpus`.
