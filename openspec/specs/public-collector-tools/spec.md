# public-collector-tools Specification

## Purpose
Gives anonymous visitors melt, junk-silver, and gold/silver ratio calculators that use Stacker Stash spot math and lead into creating a vault.

## Requirements

### Requirement: Public melt calculator
The system SHALL serve `/tools/melt` without authentication. The page SHALL let a visitor pick Gold, Silver, Platinum, Palladium, or Copper, enter purity and weight in grams or troy ounces, and see the melt estimate from the current public spot quote. Copper SHALL use the existing avoirdupois-pound to troy-ounce conversion. The result SHALL be labeled an estimate. The page SHALL link to `/register` and SHALL NOT show portfolio balances or vault items.

#### Scenario: Visitor prices one ounce of silver
- **WHEN** a visitor opens `/tools/melt`, selects Silver, `.999` purity, and `1` troy ounce, and the public silver quote is `40` USD
- **THEN** the page shows a melt estimate of `39.96` USD and labels it an estimate

#### Scenario: Signed-out visitor is not sent to login
- **WHEN** a signed-out visitor opens `/tools/melt`
- **THEN** the calculator renders and does not redirect to `/login`

### Requirement: Public junk-silver calculator
The system SHALL serve `/tools/junk-silver` without authentication. The page SHALL accept the existing constitutional presets (`US_90_CIRC`, `US_90_UNC`, `US_40_KENNEDY`, `US_35_WAR_NICKEL`, and `CA_80_SILVER`) and a face value, and SHALL show fine troy ounces and melt value using `constitutional_fine_oz` and `CONSTITUTIONAL_SILVER_FACTORS`. The result SHALL be labeled an estimate and SHALL link to registration.

#### Scenario: Ten dollars face of circulated 90 percent silver
- **WHEN** a visitor selects `US_90_CIRC` and enters `$10` face while the public silver quote is present
- **THEN** the page shows `7.15` fine troy ounces and the melt value of that weight

### Requirement: Public gold/silver ratio
The system SHALL serve `/tools/gsr` without authentication. The page SHALL show the gold/silver ratio from the public gold and silver quotes, the two quotes, and a short explanation that the ratio is gold per ounce divided by silver per ounce. If either quote is missing, the page SHALL say the quote is unavailable instead of showing zero.

#### Scenario: Both quotes are present
- **WHEN** the public gold quote is `3000` and the silver quote is `30`
- **THEN** `/tools/gsr` shows a ratio of `100`

#### Scenario: Missing quote
- **WHEN** the public silver quote is unavailable
- **THEN** the page says the ratio is unavailable and does not display `0`

### Requirement: Public spot quote has no vault data
The calculators SHALL read spot quotes from an unauthenticated endpoint that returns only metal codes and prices. The endpoint SHALL NOT require a bearer token and SHALL NOT return portfolio totals, item ids, or workspace ids. It SHALL be rate limited.

#### Scenario: Anonymous quote request
- **WHEN** a client with no session requests the public spot quote
- **THEN** the response includes metal prices and omits vault fields
