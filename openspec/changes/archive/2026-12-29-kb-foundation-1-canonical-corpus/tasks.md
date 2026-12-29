# Tasks

## 1. Model

- [x] 1.1 Define canonical tables and controlled vocabularies in `data/corpus/` and `TABLE_SPECS`, and verify the compiler builds them.
- [x] 1.2 Add Django models and migrations for canonical entities, aliases and estimates, and verify migrations apply and reverse.

## 2. Provenance and validation

- [x] 2.1 Add the source registry, review fields and field overrides, and verify compiler tests for each rejection.
- [x] 2.2 Implement license filtering and share-alike separation and verify restricted records are absent from public bundles.
- [x] 2.3 Implement domain validation with collected errors and verify one test per rule.
- [x] 2.4 Make purity and other defaulted facts nullable, update readers, and verify tests for empty values.

## 3. Conversion

- [x] 3.1 Write a conversion script for retained records with alias output and verify counts reconcile.
- [x] 3.2 Expose canonical identifiers and provenance in reference responses and verify API tests.
- [x] 3.3 Add item link fields and a backfill command and verify locked items keep their other fields.
- [x] 3.4 Label estimates in web and mobile and verify with component tests.
- [x] 3.5 Document the model in `docs/corpus-model.md` and verify its example record builds.
