#!/usr/bin/env python3
"""Compile compact, facts-only opt-in TCG franchise packs with SHA-256 manifest hashes."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT_DIR = ROOT / "backend" / "apps" / "catalog" / "fixtures" / "reference" / "compiled" / "tcg_packs"

# Compact tuple schema: [set_code, card_number, card_name, rarity]
SEED_PACKS: dict[str, dict] = {
    "pokemon": {
        "franchise": "pokemon",
        "name": "Pokémon TCG Index",
        "source": "PokemonTCG/pokemon-tcg-data (facts-only)",
        "license": "Open factual catalog identifiers (no artwork/prices)",
        "tuples": [
            ["base1", "4/102", "Charizard", "Rare Holo"],
            ["base1", "2/102", "Blastoise", "Rare Holo"],
            ["base1", "15/102", "Venusaur", "Rare Holo"],
            ["base1", "58/102", "Pikachu", "Common"],
            ["base1", "10/102", "Mewtwo", "Rare Holo"],
            ["base1", "16/102", "Zapdos", "Rare Holo"],
            ["sv3pt5", "199/165", "Charizard ex", "Special Illustration Rare"],
            ["swsh7", "215/203", "Umbreon VMAX", "Secret Rare"],
        ],
    },
    "mtg": {
        "franchise": "mtg",
        "name": "Magic: The Gathering Index",
        "source": "MTGJSON / Scryfall Bulk (facts-only)",
        "license": "Open factual catalog identifiers (no artwork/prices)",
        "tuples": [
            ["LEA", "232", "Black Lotus", "Rare"],
            ["LEA", "47", "Ancestral Recall", "Rare"],
            ["LEA", "83", "Time Walk", "Rare"],
            ["LEA", "265", "Mox Sapphire", "Rare"],
            ["LEB", "233", "Black Lotus", "Rare"],
            ["2ED", "232", "Black Lotus", "Rare"],
            ["MH2", "244", "Ragavan, Nimble Pilferer", "Mythic"],
        ],
    },
    "yugioh": {
        "franchise": "yugioh",
        "name": "Yu-Gi-Oh! TCG Index",
        "source": "YGOPRODeck Open Bulk (facts-only)",
        "license": "Open factual catalog identifiers (no artwork/prices)",
        "tuples": [
            ["LOB-001", "LOB-001", "Blue-Eyes White Dragon", "Ultra Rare"],
            ["LOB-005", "LOB-005", "Dark Magician", "Ultra Rare"],
            ["LOB-070", "LOB-070", "Red-Eyes B. Dragon", "Ultra Rare"],
            ["LOB-124", "LOB-124", "Exodia the Forbidden One", "Ultra Rare"],
            ["MRD-060", "MRD-060", "Change of Heart", "Ultra Rare"],
        ],
    },
}


def compile_tcg_packs() -> dict:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    manifest: dict[str, dict] = {}
    for pack_id, payload in SEED_PACKS.items():
        data_bytes = json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        sha = hashlib.sha256(data_bytes).hexdigest()
        fname = f"{pack_id}.json"
        (OUT_DIR / fname).write_bytes(data_bytes)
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
    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps({"schema_version": 1, "packs": manifest}, indent=2), encoding="utf-8")
    return manifest


if __name__ == "__main__":
    out = compile_tcg_packs()
    print(f"Compiled {len(out)} opt-in TCG packs -> {OUT_DIR}")
