# Spec Delta

## ADDED Requirements

### Requirement: Document policy allows Verification Lab microphone and configured media images
HTML documents SHALL send `Permissions-Policy` with `camera=(self)` and `microphone=(self)`. API responses SHALL keep camera and microphone closed. Document `img-src` SHALL add each origin in `MEDIA_IMG_ORIGINS` when that setting is non-empty.

#### Scenario: Production verification page may use the microphone
- **WHEN** a browser loads a signed-in HTML document from the frontend nginx
- **THEN** `Permissions-Policy` includes `microphone=(self)` and `camera=(self)`

#### Scenario: API responses do not grant microphone
- **WHEN** a client calls any `/api/` route
- **THEN** the response `Permissions-Policy` is `camera=(), microphone=(), geolocation=()`

#### Scenario: Object-storage redirect is an allowed image origin
- **WHEN** `MEDIA_IMG_ORIGINS` is `https://media.example.test` and the browser follows a signed media redirect to that origin
- **THEN** the document CSP `img-src` includes that origin
