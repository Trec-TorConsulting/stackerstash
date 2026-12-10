## Context

The shipped code is the source of truth for both corrections. The deadline is `35.0` seconds in `identify_images()`, which already matches the `<= 35s` requirement for the single request deadline. The Web Skip Back gate covers only Coins and Paper Notes.

## Decisions

- **Correct the spec, not the code, for the deadline.** Changing the code to 48s would lengthen the request budget, which is closer to the Gunicorn 60s worker timeout and would conflict with the `<= 35s` requirement. The spec scenario is the outlier.
- **Narrow the Skip Back requirement to Coins and Paper Notes.** The banner, Identify gate, and Save gate in `ScanAddPage.tsx` are scoped to these two categories. Widening the code to other categories is a product change and is out of scope here.
- **Add an explicit "other categories" scenario** so the narrowed scope is testable and does not read as an omission.

## Risks

- Archived change documents (`2026-12-10-allow-skip-back-on-upload`, `2026-12-10-add-openai-and-claude-byok`) still mention the broader wording. They are historical records and are intentionally not edited.
