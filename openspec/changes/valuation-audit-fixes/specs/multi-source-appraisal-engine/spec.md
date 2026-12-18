## ADDED Requirements

### Requirement: Non-Bullion SPOT_MELT Guard
The valuation engine SHALL NOT assign or retain `SPOT_MELT` as `valuation_source` for any item where `metal_type` is `NONE` or `melt_value_unit <= 0`.

#### Scenario: No-metal NGC slab is never valued as SPOT_MELT
- **WHEN** an item with `metal_type = "NONE"` (e.g., a `1948-S Jefferson Nickel` in `NGC MS 65`) is reconciled or refreshed
- **THEN** `SPOT_MELT` is excluded as a candidate valuation source and never persisted as `valuation_source`

### Requirement: Accurate Fractional and Gram Weight Normalization
Fractional and gram weight normalization SHALL preserve explicit gram weights (including decimal grams such as `1.6g` and `1g` character/Finecard silver bars) and `1 oz` copper rounds without defaulting to `1/500 ozt` (`0.002 ozt` / `0.001998 ozt` fine) or `1 ozt`.

#### Scenario: Decimal gram silver round preserves gram weight
- **WHEN** an item title specifies `1.6g` (e.g., `Dbd Cannabis Leaf 1.6g Silver Round`)
- **THEN** normalization does not force `1/500_OZ_T` (`0.002 ozt`) and preserves `1.6 G` (`~0.0514 ozt` fine silver)

#### Scenario: 1 oz copper round is not misread as 1/500 ozt
- **WHEN** an item title specifies `1 Oz .999 Copper` without a `1/500` stamp
- **THEN** fractional metal normalization does not overwrite its weight with `0.002 ozt`

### Requirement: Impossible Grade and Series-Year Sanity Checks
The valuation and identity pipeline SHALL flag or sanitize impossible grade/holder combinations (such as `MS70` on `OTHER`/third-tier holders for business-strike coins) and impossible series years (such as Barber Half Dollars outside `1892-1915`) before valuation and AI estimation.

#### Scenario: Impossible MS70 on third-tier business-strike quarter is capped
- **WHEN** a `2000-P` business-strike State Quarter has `grading_service = "OTHER"` and `grade = "MS70"`
- **THEN** valuation treats the grade as unverified/impossible for a business strike and caps it to raw/circulating baseline rather than MS70 Tier-1 pricing

#### Scenario: Out-of-range series year is flagged before valuation
- **WHEN** a `Barber Half Dollar` carries an impossible year such as `1991` (outside `1892-1915`)
- **THEN** the sanity check records a warning/driver and avoids treating the impossible year as a valid date

### Requirement: Key-Date and Variety Protection in Local Pricing
`LOCAL_GUIDE` lookup SHALL NOT short-circuit post-1964 US coins to generic circulating clad baselines when `is_key_date` is True or a recognized key-date/semi-key variety (such as `1970-S Small Date`) is present.

#### Scenario: 1970-S Small Date Lincoln Cent bypasses generic clad cent pricing
- **WHEN** `lookup_local_price` evaluates a `1970-S Small Date Lincoln Memorial Cent` (or any item with `is_key_date = True`)
- **THEN** it does not return the generic `coin:us:circulating_clad:cent` baseline, allowing numismatic guide/AI/comps valuation to prevail
