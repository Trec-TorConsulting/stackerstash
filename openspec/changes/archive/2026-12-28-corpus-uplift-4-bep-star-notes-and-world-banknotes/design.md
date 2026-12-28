# Design

## Approach
Use public-domain Bureau of Engraving and Printing (BEP) print-run thresholds and series/district mappings. Store star-note runs in `us_star_runs.json` as `StaticBanknoteSpec(record_kind="STAR_RUN")` records. Keep `lookup_star_note_run()` fast and resilient to formatting differences between OCR/user input (`1957-B`, `1957B`, `$1`, `1`, `1.0`) and stored DB fields.
