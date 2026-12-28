## ADDED Requirements

### Requirement: Expanded World and Ancient Taxonomy Corpus
`data/corpus/world_ancient_taxonomy.csv` SHALL contain at least 400 clean-room rows spanning 60+ world countries/regions and ancient Greek, Roman, Byzantine, and Medieval coinage aligned with open numismatic concepts.

#### Scenario: World and ancient taxonomy compiles and syncs to Postgres
- **WHEN** `compile_static_corpus.py` and `seed_static_reference_catalog()` execute
- **THEN** at least 400 world and ancient taxonomy rows are compiled and indexed in `StaticNumismaticSpec`
