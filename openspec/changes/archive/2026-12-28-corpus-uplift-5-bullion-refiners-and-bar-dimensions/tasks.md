# Tasks

- [x] 1.1 Expand `data/corpus/bullion_refiners.csv` to 220+ rows (LBMA, sovereign, boutique, Geiger, Valcambi, Element Titanium/Copper, Mount Everest Mint, fractional cards) and sync fallback copy in `backend/apps/catalog/reference_data/`.
- [x] 1.2 Upgrade `lookup_refiner_stamp()` in `refiners.py` to search all CSV rows dynamically by name/OCR keywords, metal, and weight.
- [x] 1.3 Recompile static corpus and verify dynamic refiner/dimension matching via pytest.
