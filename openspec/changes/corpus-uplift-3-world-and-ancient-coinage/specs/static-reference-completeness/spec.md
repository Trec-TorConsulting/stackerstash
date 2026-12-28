# Spec Delta

## ADDED Requirements

### Requirement: Expanded world and ancient coinage taxonomy
`data/corpus/world_ancient_taxonomy.csv` SHALL contain at least 120 clean-room rows spanning at least 20 countries and ancient empires (including 1.5 oz Austrian Silver Philharmonic, Mexico 1957–1967 Peso, Greece Drachma, and pre/post-2016 Chinese Pandas), compiled cleanly into `corpus_world_and_ancient.json` and seeded into `StaticNumismaticSpec`.

#### Scenario: World coinage lookup resolves Austria Philharmonic and Greece Drachma
- **WHEN** `compile_static_corpus.py` compiles `world_ancient_taxonomy.csv`
- **THEN** the compiled `world_ancient` chunk and `corpus_world_and_ancient.json` contain at least 120 rows including Austria 1.5 oz Philharmonic, Mexico Peso, and Greece Drachma entries
