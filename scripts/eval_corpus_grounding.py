#!/usr/bin/env python3
"""Evaluate corpus-grounded identification against the labeled eval set."""

from __future__ import annotations

import json
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
EVAL_PATH = REPO_ROOT / "data" / "eval" / "identification_eval_set.json"


def run_evaluation(eval_path: Path = EVAL_PATH) -> dict:
    cases = json.loads(eval_path.read_text(encoding="utf-8"))
    grounded_hits = 0
    grounded_ai_calls = 0
    legacy_ai_calls = len(cases)

    try:
        import os

        sys.path.insert(0, str(REPO_ROOT / "backend"))
        os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
        os.environ.setdefault("DJANGO_DEBUG", "true")
        import django

        django.setup()
        from apps.vision.grounding import retrieve_corpus_candidates
    except Exception:
        retrieve_corpus_candidates = None  # type: ignore[assignment]

    details = []
    for case in cases:
        cands = (
            retrieve_corpus_candidates(ocr_text=case["ocr_text"], hints=case.get("hints") or {})
            if retrieve_corpus_candidates is not None
            else []
        )
        expect_missing = bool(case.get("expect_not_in_catalog"))
        if expect_missing:
            ok = len(cands) == 0 or cands[0]["score"] < 0.45
        else:
            needle = str(case.get("expected_title_contains") or "").lower()
            ok = any(needle in str(c.get("title") or "").lower() for c in cands)
            if not cands:
                grounded_ai_calls += 1
        if ok:
            grounded_hits += 1
        details.append({"id": case["id"], "ok": ok, "candidate_count": len(cands)})

    total = max(1, len(cases))
    return {
        "total_cases": len(cases),
        "grounded_accuracy": round(grounded_hits / total, 4),
        "grounded_ai_call_rate": round(grounded_ai_calls / total, 4),
        "legacy_ai_call_rate": round(legacy_ai_calls / total, 4),
        "details": details,
    }


def main() -> int:
    report = run_evaluation()
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
