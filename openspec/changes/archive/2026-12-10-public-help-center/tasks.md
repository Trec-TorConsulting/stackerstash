# Tasks

## 1. Demo vault and screenshots

- [x] 1.1 Confirm a demo workspace on `https://stackerstash.com` that contains only fake items. If none exists, stop and ask. Do not use a personal vault. Verify by signing into that workspace and seeing no personal collection.
- [x] 1.2 Capture one production screenshot per article topic in the help-center spec (web desktop for product screens, iPhone for the iPhone scan article). Save them under the frontend public help image path. Verify each file opens and shows no API key, card number, personal collection, or cluster hostname.
- [x] 1.3 Write alt text next to each image in the article catalog. Verify every image path used by an article exists on disk.

## 2. Help articles and search

- [x] 2.1 Add the article catalog covering every topic required by the help-center spec, in plain language, using the live control names (**Guided Scan**, **1x / 2x / 3x**, green-lock snap on the iPhone back). Verify a catalog test fails if any required topic is missing.
- [x] 2.2 Add `/docs` and `/docs/:slug` for logged-out visitors (public header and footer) and signed-in users (app shell). Unknown slugs show a not-found state with a link to `/docs`. Verify with a frontend test that `/docs` renders the search box without a session and that an unknown slug does not redirect to the dashboard.
- [x] 2.3 Filter articles in the browser by title, summary, and headings. Verify a test that `import` shows the CSV article and a nonsense query shows the empty state.
- [x] 2.4 Add Help to the signed-in shell linking to `/docs`. Verify a layout test finds that link.

## 3. Public navigation

- [x] 3.1 Add Docs to the public header, the mobile nav drawer, and the site footer. Verify `marketingSeo` or the header test expects the `/docs` link on desktop and in the mobile drawer.

## 4. Search indexing

- [x] 4.1 Prerender `/docs` and every article path, add them to `sitemap.xml` with `<lastmod>`, and keep `/docs` allowed in `robots.txt`. Verify the existing SEO test lists `/docs` and one article in the sitemap and that prerender HTML for an article contains its heading.
- [x] 4.2 Set a distinct title and description on the help home and on each article. Verify a test reads the article title from the document head for one article route.

## 5. Developer copy pointer

- [x] 5.1 Add a line at the top of `docs/USER_GUIDE.md` pointing customer readers to `https://stackerstash.com/docs`. Leave the rest of that file as the developer copy. Verify the file starts with that URL and still contains the CoinSnap migration steps.

## 6. Integration check

- [x] 6.1 Run the frontend unit tests that cover help, header, footer, and SEO, plus `npx tsc --noEmit` in `frontend`. Verify the commands exit 0.
