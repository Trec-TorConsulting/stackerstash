# help-center Specification

## Purpose
Give collectors, dealers, and operators a searchable help center on the public site and inside the signed-in app, with plain-language how-tos and real screenshots.

## Requirements

### Requirement: Public and signed-in help home
The system SHALL serve `/docs` to logged-out visitors and to signed-in users. The page SHALL show a labeled search box, topic groups, and a link to every article. It SHALL NOT require sign-in.

#### Scenario: Logged-out visitor opens the help home
- **WHEN** a visitor opens `/docs` without a session
- **THEN** the page shows the search box, the topic groups, and article links inside the public header and footer

#### Scenario: Signed-in user opens the same help home
- **WHEN** a signed-in user opens `/docs` from the app shell
- **THEN** the same articles are available and the app shell remains usable, including a way back to the vault

### Requirement: Topic search
The help home SHALL filter articles as the reader types. A match is an article whose title, summary, or heading contains the query, ignoring case. The filter SHALL run in the browser without a docs vendor.

#### Scenario: Reader searches for a task
- **WHEN** a reader types `import` into the help search box
- **THEN** the CSV import article is listed and articles that do not match are hidden

#### Scenario: Search finds nothing
- **WHEN** a reader types a query that matches no article
- **THEN** the page says nothing matched and stays on `/docs`

### Requirement: Task articles for the current product
The help center SHALL include a short how-to for every signed-in destination and for creating a vault, web scan, iPhone scan, presets, photo upload, CSV import, appraisals, vault sharing, plans, self-hosting, billing operations, and the API. Articles SHALL use the product's visible control names and SHALL NOT tell the reader to open localhost.

#### Scenario: Reader opens the iPhone scan article
- **WHEN** a reader opens the iPhone scan article
- **THEN** the article explains that the front starts at 1x, the back returns to 1x, and the photo is taken when the brackets turn green

#### Scenario: Reader looks for a signed-in destination
- **WHEN** a reader searches the help home for Dashboard, Vault, Scan, Containers, Albums, Want-List, Alerts, Deal Finder, Submissions, Group Grading, Verify Lab, Tax Center, Insurance, Emergency, Dealer Desk, POS, or Settings
- **THEN** each of those names returns at least one article

#### Scenario: Reader looks for intake and operator topics
- **WHEN** a reader searches for create a vault, Guided Scan, import, appraisals, sharing, billing, self-host, or API
- **THEN** each search returns at least one article

### Requirement: Screenshots from a production demo vault
Every article SHALL show at least one screenshot of the real product with alt text that describes the screen. Screenshots SHALL be captured from a demo workspace on `https://stackerstash.com`. They SHALL NOT show a personal collection, an API key, a card number, or an internal cluster hostname.

#### Scenario: Article shows a product screenshot
- **WHEN** a reader opens any help article
- **THEN** the article shows a screenshot with alt text, and the image loads on the public page

#### Scenario: Unknown article address
- **WHEN** a reader opens `/docs/` plus a slug that is not an article
- **THEN** the page says the article was not found and links back to `/docs`

### Requirement: Help entry points
The public header, the public mobile navigation drawer, and the site footer SHALL link to `/docs`. The signed-in app shell SHALL include a Help control that navigates to `/docs`.

#### Scenario: Visitor uses the header Docs link
- **WHEN** a visitor activates Docs in the public header or footer
- **THEN** the browser navigates to `/docs`

#### Scenario: Signed-in user uses Help
- **WHEN** a signed-in user activates Help in the app shell
- **THEN** the browser navigates to `/docs` without signing them out
