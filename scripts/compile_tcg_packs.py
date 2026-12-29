#!/usr/bin/env python3
"""Compile compact, facts-only opt-in TCG & Sports Card packs with SHA-256 manifest hashes.

Reads ONLY checked-in input files under data/corpus/tcg_packs/*.json (plus optional
--ingest-open-bulk JSON directory). Omits any pack with 0 cards from manifest.json and
requires verified citations on every compiled card record.
"""

from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
INPUT_DIR = ROOT / "data" / "corpus" / "tcg_packs"
OUT_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled" / "tcg_packs"


def _normalize_card(raw: Any, default_pub: str = "", default_loc: str = "") -> dict[str, Any] | None:
    if isinstance(raw, dict):
        sc = str(raw.get("set_code") or "").strip()
        cn = str(raw.get("card_number") or "").strip()
        nm = str(raw.get("card_name") or raw.get("name") or "").strip()
        rr = str(raw.get("rarity") or "").strip()
        pub = str(raw.get("citation_publisher") or default_pub).strip()
        loc = str(raw.get("citation_locator") or default_loc).strip()
        extra = {
            k: v
            for k, v in raw.items()
            if k not in {"set_code", "card_number", "card_name", "name", "rarity", "citation_publisher", "citation_locator"}
            and v not in (None, "")
        }
    elif isinstance(raw, list) and len(raw) >= 4:
        sc, cn, nm, rr = str(raw[0]).strip(), str(raw[1]).strip(), str(raw[2]).strip(), str(raw[3]).strip()
        pub = str(raw[4]).strip() if len(raw) >= 5 else default_pub
        loc = str(raw[5]).strip() if len(raw) >= 6 else default_loc
        extra = {}
    else:
        return None
    if not sc or not cn or not nm:
        return None
    if not pub or not loc:
        raise ValueError(f"Card {sc} {cn} ({nm}) is missing citation_publisher or citation_locator")
    return {
        "set_code": sc,
        "card_number": cn,
        "card_name": nm,
        "rarity": rr,
        "citation_publisher": pub,
        "citation_locator": loc,
        **extra,
    }


def _load_input_packs(input_dir: Path) -> dict[str, dict[str, Any]]:
    packs: dict[str, dict[str, Any]] = {}
    if not input_dir.exists():
        return packs
    for path in sorted(input_dir.glob("*.json")):
        pack_id = path.stem
        raw = json.loads(path.read_text(encoding="utf-8"))
        if not isinstance(raw, dict):
            raise ValueError(f"TCG pack input {path} must be a JSON object")
        default_pub = str(raw.get("citation_publisher") or "").strip()
        default_loc = str(raw.get("citation_locator") or "").strip()
        raw_cards = raw.get("cards") if isinstance(raw.get("cards"), list) else (raw.get("tuples") or [])
        seen: set[tuple[str, str]] = set()
        cards: list[dict[str, Any]] = []
        tuples: list[list[str]] = []
        for entry in raw_cards:
            card = _normalize_card(entry, default_pub=default_pub, default_loc=default_loc)
            if card is None:
                continue
            key = (card["set_code"].lower(), card["card_number"].lower())
            if key in seen:
                continue
            seen.add(key)
            cards.append(card)
            tuples.append([card["set_code"], card["card_number"], card["card_name"], card["rarity"]])
        packs[pack_id] = {
            "franchise": str(raw.get("franchise") or pack_id),
            "name": str(raw.get("name") or pack_id),
            "source": str(raw.get("source") or ""),
            "license": str(raw.get("license") or "Open factual catalog identifiers (no artwork/prices)"),
            "cards": cards,
            "tuples": tuples,
        }
    return packs


def compile_tcg_packs(
    *,
    input_dir: Path = INPUT_DIR,
    out_dir: Path = OUT_DIR,
    ingest_open_bulk: str = "",
) -> dict[str, dict[str, Any]]:
    bulk_dir = Path(ingest_open_bulk) if ingest_open_bulk else None
    out_dir.mkdir(parents=True, exist_ok=True)
    packs = _load_input_packs(input_dir)

    if bulk_dir and bulk_dir.exists():
        for bfile in sorted(bulk_dir.glob("*.json")):
            pid = bfile.stem
            bdata = json.loads(bfile.read_text(encoding="utf-8"))
            rows = bdata if isinstance(bdata, list) else (bdata.get("cards") or bdata.get("tuples") or [])
            default_pub = str(bdata.get("citation_publisher") or "") if isinstance(bdata, dict) else ""
            default_loc = str(bdata.get("citation_locator") or "") if isinstance(bdata, dict) else ""
            pack = packs.setdefault(
                pid,
                {
                    "franchise": pid,
                    "name": pid,
                    "source": str(bdata.get("source") or "") if isinstance(bdata, dict) else "",
                    "license": "Open factual catalog identifiers (no artwork/prices)",
                    "cards": [],
                    "tuples": [],
                },
            )
            seen_k = {(c["set_code"].lower(), c["card_number"].lower()) for c in pack["cards"]}
            for r in rows:
                card = _normalize_card(r, default_pub=default_pub, default_loc=default_loc)
                if card is None:
                    continue
                k = (card["set_code"].lower(), card["card_number"].lower())
                if k not in seen_k:
                    seen_k.add(k)
                    pack["cards"].append(card)
                    pack["tuples"].append([card["set_code"], card["card_number"], card["card_name"], card["rarity"]])

    manifest: dict[str, dict[str, Any]] = {}
    written_files: set[str] = {"manifest.json"}
    for pack_id, payload in sorted(packs.items()):
        # Omit empty packs from the published manifest.
        if not payload["tuples"]:
            continue
        data_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True, ensure_ascii=False).encode("utf-8")
        sha = hashlib.sha256(data_bytes).hexdigest()
        fname = f"{pack_id}.json"
        (out_dir / fname).write_bytes(data_bytes)
        written_files.add(fname)
        manifest[pack_id] = {
            "id": pack_id,
            "name": payload["name"],
            "file": fname,
            "sha256": sha,
            "size_bytes": len(data_bytes),
            "card_count": len(payload["tuples"]),
            "source": payload["source"],
            "license": payload["license"],
            "schema": ["set_code", "card_number", "card_name", "rarity"],
        }

    # Remove stale compiled pack files no longer in the manifest.
    for stale in out_dir.glob("*.json"):
        if stale.name not in written_files:
            stale.unlink()

    manifest_path = out_dir / "manifest.json"
    manifest_path.write_text(json.dumps({"schema_version": 2, "packs": manifest}, indent=2) + "\n", encoding="utf-8")
    return manifest


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=INPUT_DIR, help="Directory of checked-in TCG pack JSON inputs")
    parser.add_argument("--out-dir", type=Path, default=OUT_DIR, help="Output directory for compiled packs and manifest")
    parser.add_argument("--ingest-open-bulk", type=str, default="", help="Optional directory containing local open bulk JSONs")
    args = parser.parse_args()
    out = compile_tcg_packs(
        input_dir=args.input_dir,
        out_dir=args.out_dir,
        ingest_open_bulk=args.ingest_open_bulk,
    )
    for pid, meta in out.items():
        print(f"  pack {pid:14s}: {meta['card_count']:4d} cards ({meta['size_bytes']:,} B)")
    print(f"Compiled {len(out)} opt-in TCG/Sports packs -> {args.out_dir}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
