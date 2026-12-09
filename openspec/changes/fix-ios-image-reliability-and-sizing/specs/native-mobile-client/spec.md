# Spec Delta

## ADDED Requirements

### Requirement: Resilient cached and downsampled remote image rendering on native mobile
The native mobile client SHALL render remote item photos using a disk- and memory-cached image component (`expo-image`) with native downsampling, a visible fallback placeholder on load failure, progressive thumbnail-to-full-res loading in item detail views, and automatic recovery when persisted cache entries contain expired signed media URLs.

#### Scenario: Vault list renders cached thumbnails with error fallback
- **WHEN** a user scrolls through the Vault item list on iOS or Android and a thumbnail URL fails to load or is temporarily unreachable
- **THEN** the client renders cached thumbnails from memory/disk when available, downsamples images to the display slot size, and displays a clean fallback placeholder instead of a blank box on error

#### Scenario: Expired signed URL from persisted query cache recovers on app resume
- **WHEN** the mobile app resumes with persisted TanStack Query items whose HMAC-signed `/media/s/` URLs have expired and an image load fails
- **THEN** the client triggers a bounded refetch of the affected item/list query to obtain fresh signed URLs and re-renders the image automatically without requiring manual pull-to-refresh

#### Scenario: Item detail carousel loads thumbnail progressively before full resolution
- **WHEN** a user opens `ItemDetailScreen` for an item with both `thumbnail_url` and full-size `url`
- **THEN** the hero carousel displays the cached thumbnail immediately as a placeholder while loading the full-resolution photo so the screen never flashes blank
