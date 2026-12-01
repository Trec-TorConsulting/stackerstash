from apps.catalog.taxonomy import MAIN_PAPER, seed_taxonomy
from apps.vision.services import _enrich_identify_taxonomy, _normalize_candidate


def test_normalize_includes_field_confidences():
    cand = _normalize_candidate(
        {
            "title": "Utah Goldback",
            "category": "PAPER",
            "ai_confidence": 0.8,
            "cert_number": "",
        }
    )
    assert "field_confidences" in cand
    assert cand["field_confidences"].get("title", 0) >= 0.8


def test_enrich_taxonomy_path_goldback(db):
    seed_taxonomy(force=True)
    cand = _normalize_candidate(
        {
            "title": "Nevada Goldback 1",
            "category": "PAPER",
            "country": "United States",
            "ai_confidence": 0.85,
        }
    )
    enriched = _enrich_identify_taxonomy(cand, grounded=True)
    assert enriched["taxonomy_path"] == f"{MAIN_PAPER}/Goldback"
    assert enriched.get("taxonomy_path_grounded") is True
    assert "taxonomy_path" in enriched["field_confidences"]
