# Spec Delta

## ADDED Requirements

### Requirement: Public collector tools are crawlable
The production build SHALL prerender `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr` with a unique `h1`, description, canonical URL, and social tags. `/robots.txt` SHALL allow those paths. `/sitemap.xml` SHALL list each of them. The service worker SHALL NOT substitute the app shell for those paths in a way that hides the prerendered content from a no-JS crawler.

#### Scenario: Crawler fetches the melt tool without JavaScript
- **WHEN** a crawler requests the built HTML for `/tools/melt`
- **THEN** the HTML contains the melt calculator heading and a canonical URL of `https://stackerstash.com/tools/melt`

#### Scenario: Sitemap lists the three tools
- **WHEN** a crawler requests `/sitemap.xml`
- **THEN** the sitemap contains locations for `/tools/melt`, `/tools/junk-silver`, and `/tools/gsr`
