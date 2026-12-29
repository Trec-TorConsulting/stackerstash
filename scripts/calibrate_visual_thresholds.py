#!/usr/bin/env python3
"""Calibrate per-category visual embedding thresholds from a held-out evaluation JSON."""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path


def calibrate(samples: list[dict], *, precision_target: float = 0.95) -> dict:
    by_cat: dict[str, list[dict]] = defaultdict(list)
    for row in samples:
        if isinstance(row, dict):
            by_cat[str(row.get("category") or "COIN").upper()].append(row)

    report: dict[str, dict] = {}
    for cat, rows in sorted(by_cat.items()):
        best: dict | None = None
        for step in range(75, 99):
            thr = round(step / 100.0, 2)
            accepted = [r for r in rows if float(r.get("top1_similarity") or 0.0) >= thr]
            if not accepted:
                continue
            correct = sum(1 for r in accepted if bool(r.get("correct")))
            prec = correct / len(accepted)
            if prec >= precision_target:
                best = {
                    "min_sim": thr,
                    "min_margin": 0.06,
                    "precision": round(prec, 4),
                    "accepted": len(accepted),
                    "total": len(rows),
                    "enabled": True,
                }
                break
        if best is None:
            report[cat] = {
                "min_sim": 0.90,
                "min_margin": 0.06,
                "precision": 0.0,
                "accepted": 0,
                "total": len(rows),
                "enabled": False,
            }
        else:
            report[cat] = best
    return report


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--eval-json", type=Path, default=None)
    parser.add_argument("--precision-target", type=float, default=0.95)
    args = parser.parse_args()
    samples = json.loads(args.eval_json.read_text(encoding="utf-8")) if args.eval_json else []
    print(json.dumps(calibrate(samples, precision_target=args.precision_target), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
