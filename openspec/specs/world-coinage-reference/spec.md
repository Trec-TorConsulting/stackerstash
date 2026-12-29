# world-coinage-reference Specification

## Purpose

Identifies world coins and their precious metal content, including coins dated or inscribed in other systems.

## Requirements

### Requirement: Circulating silver by denomination and era
For Canada, Mexico, the United Kingdom, Germany, Switzerland and Australia, the corpus SHALL record each silver circulating denomination by composition period from 1850 until silver ended, with weight, fineness, diameter and fine silver content.

#### Scenario: Canada
- **WHEN** Canadian dimes of 1919 and 1920 are queried
- **THEN** fineness is 0.925 and 0.800 respectively

#### Scenario: United Kingdom
- **WHEN** British shillings of 1919 and 1921 are queried
- **THEN** fineness is 0.925 and 0.500 respectively

#### Scenario: Germany
- **WHEN** a 1936 German 5 Reichsmark is queried
- **THEN** fineness is 0.900

#### Scenario: Switzerland
- **WHEN** a 1969 Swiss 5 francs is queried
- **THEN** the silver issue is available

### Requirement: Transition years
When silver and base metal versions share a denomination and year, both SHALL be recorded and identification SHALL ask for distinguishing evidence.

#### Scenario: 1968 Canada
- **WHEN** a 1968 Canadian dime is identified without further evidence
- **THEN** both compositions are offered

### Requirement: Composition from data
Composition for covered world coins SHALL come from these records.

#### Scenario: Mexico
- **WHEN** a 1950 Mexican silver peso is enriched
- **THEN** composition comes from its record

### Requirement: Calendar conversion
The system SHALL convert dates from Islamic Hijri, Solar Hijri, Japanese era, Minguo, Buddhist, Hebrew and Ethiopian calendars, and regnal years where a reign table exists, into Gregorian years or ranges, keeping the original text.

#### Scenario: Japanese era
- **WHEN** Showa 39 is read on a Japanese coin
- **THEN** the result is 1964

#### Scenario: Minguo
- **WHEN** year 23 is read on a Republic of China coin
- **THEN** the result is 1934

#### Scenario: Spanning year
- **WHEN** a Hijri year spans two Gregorian years
- **THEN** both years are returned as a range

#### Scenario: Invalid
- **WHEN** an era year beyond that era's length is read
- **THEN** no conversion is returned

### Requirement: Numeral systems
The system SHALL read Eastern Arabic, Persian, Chinese, Japanese, Thai, Korean, Devanagari, Hebrew and Roman numerals in dates and denominations.

#### Scenario: Persian digits
- **WHEN** a date in Persian digits is read
- **THEN** its numeric value is returned

### Requirement: Context selects the calendar
The calendar SHALL be chosen from the issuer and period. If more than one reading is plausible, all SHALL be offered.

#### Scenario: Ambiguous
- **WHEN** an issuer used two calendars in the same period
- **THEN** both readings are offered

### Requirement: Legend index
The corpus SHALL index legends in their native scripts and transliterations to issuers and periods for every issuer it covers and for the issuers on the legend checklist.

#### Scenario: Native legend
- **WHEN** "CONFOEDERATIO HELVETICA" is read
- **THEN** Switzerland is returned

#### Scenario: Non-Latin
- **WHEN** a legend in Arabic script on the checklist is read
- **THEN** the matching issuer is returned

#### Scenario: Shared legend
- **WHEN** a legend was used by several issuers
- **THEN** each is returned with its period

### Requirement: Same results offline
Calendar, numeral and legend resolution SHALL give identical results on server, web and mobile.

#### Scenario: Shared cases
- **WHEN** the shared conversion cases run on all platforms
- **THEN** results match
