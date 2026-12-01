from apps.vision.identify_merge import merge_identify_faces


def test_merge_prefers_cert_from_label_face_and_title_from_other():
    front = {
        "title": "Graded Slab",
        "cert_number": "1234567-001",
        "grading_service": "NGC",
        "grade": "MS70",
        "ai_confidence": 0.7,
        "field_confidences": {
            "cert_number": 0.95,
            "grading_service": 0.9,
            "grade": 0.9,
            "title": 0.4,
        },
    }
    back = {
        "title": "2020 American Silver Eagle",
        "year": "2020",
        "country": "United States",
        "ai_confidence": 0.8,
        "field_confidences": {"title": 0.85, "year": 0.8, "country": 0.75},
    }
    result = merge_identify_faces(front, back)
    assert result.merged["cert_number"] == "1234567-001"
    assert result.merged["grading_service"] == "NGC"
    assert result.merged["title"] == "2020 American Silver Eagle"
    assert result.merged["year"] == "2020"


def test_merge_surfaces_year_conflict_on_near_tie():
    front = {
        "year": "1921",
        "title": "Morgan Dollar",
        "ai_confidence": 0.72,
        "field_confidences": {"year": 0.72, "title": 0.7},
    }
    back = {
        "year": "1922",
        "title": "Peace Dollar",
        "ai_confidence": 0.70,
        "field_confidences": {"year": 0.70, "title": 0.68},
    }
    result = merge_identify_faces(front, back)
    conflict_fields = {c.field for c in result.conflicts}
    assert "year" in conflict_fields
    assert result.merged["year"] in {"1921", "1922"}


def test_merge_single_face_passthrough():
    only = {"title": "Goldback", "taxonomy_path": "Paper Currency/Goldback", "ai_confidence": 0.9}
    result = merge_identify_faces(only, None)
    assert result.merged["title"] == "Goldback"
    assert result.conflicts == []
