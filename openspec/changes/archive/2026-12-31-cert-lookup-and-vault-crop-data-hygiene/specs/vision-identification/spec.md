## ADDED Requirements

### Requirement: Slab cropper isolates centered holders on textured or glare-lit mats
The backend slab extractor (`extract_coin_and_slab_images` / `detect_subject_crop_box`) SHALL isolate centered rectangular graded slabs even when surrounded by textured/reflective desk mats or peripheral desk edges, and SHALL orient 180-degree upside-down slab photos upright when label/barcode features appear in the lower half.

#### Scenario: Centered slab on reflective carbon-fiber desk mat is cropped
- **WHEN** an uncropped `1536x2048` photo of a PCGS/NGC slab on a reflective desk mat is processed
- **THEN** the backend returns a cropped slab image tightly bounding the holder rather than falling back to the uncropped full frame

### Requirement: Idempotent vault photo and metadata hygiene repair
The backend SHALL provide a `repair_vault_hygiene` management command that re-crops/upright-orients uncropped or mis-oriented slab photos, cleans `.grade` suffixes from PCGS cert numbers, and corrects known metal/fine-weight/denomination mismatches against canonical coin specifications.

#### Scenario: Repair command fixes uncropped photos and erroneous melt weights
- **WHEN** `manage.py repair_vault_hygiene --workspace <id>` runs on a workspace with uncropped slab photos or clad coins carrying non-zero silver weight
- **THEN** uncropped photos are cropped and oriented upright, and erroneous metal/weight/denomination fields are corrected idempotently
