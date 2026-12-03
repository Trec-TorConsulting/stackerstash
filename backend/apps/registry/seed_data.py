"""Canonical flagship registry templates (pure data; seeded idempotently by `seed_registry_templates`).

Each slot is ``(label, match_criteria, weight, is_key_date)``. Supported criteria keys (see
``engine.slot_matches``): ``year``, ``year_min``, ``year_max``, ``mint_mark``, ``denomination``,
``keywords_any``, ``card_set``, ``card_number``.
"""

from __future__ import annotations

from typing import Any

SlotSpec = tuple[str, dict[str, Any], float, bool]
TemplateSpec = dict[str, Any]

KEY_WEIGHT = 1.5

# ---------------------------------------------------------------------------
# Morgan Dollars (1878-1904, 1921) - 96 date/mint slots
# ---------------------------------------------------------------------------
_MORGAN_MINTS: dict[int, tuple[str, ...]] = {1878: ("P", "CC", "S")}
for _y in range(1879, 1886):
    _MORGAN_MINTS[_y] = ("P", "CC", "O", "S")
for _y in range(1886, 1889):
    _MORGAN_MINTS[_y] = ("P", "O", "S")
for _y in range(1889, 1894):
    _MORGAN_MINTS[_y] = ("P", "CC", "O", "S")
for _y in range(1894, 1905):
    _MORGAN_MINTS[_y] = ("P", "O", "S")
_MORGAN_MINTS[1921] = ("P", "D", "S")

_MORGAN_KEYS = {
    (1879, "CC"), (1881, "CC"), (1884, "CC"), (1889, "CC"), (1892, "S"), (1893, "CC"), (1893, "S"),
    (1894, "P"), (1895, "P"), (1895, "O"), (1895, "S"), (1896, "O"), (1901, "P"), (1903, "O"),
    (1904, "S"),
}


def _morgan_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for year, mints in _MORGAN_MINTS.items():
        for mint in mints:
            key = (year, mint) in _MORGAN_KEYS
            slots.append(
                (
                    f"{year}-{mint} Morgan Dollar" if mint != "P" else f"{year} Morgan Dollar",
                    {"year": year, "mint_mark": mint, "denomination": "dollar", "keywords_any": ["morgan"]},
                    KEY_WEIGHT if key else 1.0,
                    key,
                )
            )
    return slots


# ---------------------------------------------------------------------------
# Lincoln Cents (Wheat era 1909-1958)
# ---------------------------------------------------------------------------
_LINCOLN_MINTS: dict[int, tuple[str, ...]] = {1910: ("P", "S")}
for _y in range(1911, 1921):
    _LINCOLN_MINTS[_y] = ("P", "D", "S")
_LINCOLN_MINTS[1921] = ("P", "S")
_LINCOLN_MINTS[1922] = ("D",)
_LINCOLN_MINTS[1923] = ("P", "S")
for _y in range(1924, 1932):
    _LINCOLN_MINTS[_y] = ("P", "D", "S")
for _y in (1932, 1933, 1934):
    _LINCOLN_MINTS[_y] = ("P", "D")
for _y in range(1935, 1956):
    _LINCOLN_MINTS[_y] = ("P", "D", "S")
for _y in (1956, 1957, 1958):
    _LINCOLN_MINTS[_y] = ("P", "D")

_LINCOLN_KEYS = {
    (1910, "S"), (1911, "S"), (1912, "S"), (1913, "S"), (1914, "D"), (1914, "S"), (1915, "S"),
    (1922, "D"), (1924, "D"), (1926, "S"), (1931, "S"),
}


def _lincoln_slots() -> list[SlotSpec]:
    base = {"denomination": "cent", "keywords_any": ["lincoln", "wheat"]}
    slots: list[SlotSpec] = [
        ("1909 VDB Lincoln Cent", {**base, "year": 1909, "mint_mark": "P", "keywords_any": ["vdb"]}, 1.0, False),
        ("1909-S VDB Lincoln Cent", {**base, "year": 1909, "mint_mark": "S", "keywords_any": ["vdb"]}, 2.0, True),
        ("1909 Lincoln Cent", {**base, "year": 1909, "mint_mark": "P", "exclude_keywords": ["vdb"]}, 1.0, False),
        (
            "1909-S Lincoln Cent",
            {**base, "year": 1909, "mint_mark": "S", "exclude_keywords": ["vdb"]},
            KEY_WEIGHT,
            True,
        ),
    ]
    for year, mints in _LINCOLN_MINTS.items():
        for mint in mints:
            key = (year, mint) in _LINCOLN_KEYS
            label = f"{year}-{mint} Lincoln Cent" if mint != "P" else f"{year} Lincoln Cent"
            slots.append((label, {**base, "year": year, "mint_mark": mint}, KEY_WEIGHT if key else 1.0, key))
    return slots


# ---------------------------------------------------------------------------
# American Silver Eagles (1986-2025)
# ---------------------------------------------------------------------------
def _ase_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for year in range(1986, 2026):
        base = {"year": year, "denomination": "dollar", "keywords_any": ["silver eagle", "american eagle"]}
        if year == 2021:
            slots.append(("2021 Silver Eagle (Type 1)", {**base, "keywords_any": ["type 1", "heraldic"]}, 1.0, False))
            slots.append(("2021 Silver Eagle (Type 2)", {**base, "keywords_any": ["type 2", "landing"]}, 1.0, False))
            continue
        key = year == 1996
        slots.append((f"{year} American Silver Eagle", base, KEY_WEIGHT if key else 1.0, key))
    return slots


# ---------------------------------------------------------------------------
# Dansco 7070 US Type Set (type-coin checklist)
# ---------------------------------------------------------------------------
def _type(label: str, denom: str, lo: int, hi: int, *keywords: str, key: bool = False) -> SlotSpec:
    return (
        label,
        {"denomination": denom, "year_min": lo, "year_max": hi, "keywords_any": list(keywords)},
        KEY_WEIGHT if key else 1.0,
        key,
    )


_DANSCO_7070: list[SlotSpec] = [
    _type("Flowing Hair / Large Cent", "cent", 1793, 1857, "large cent", "liberty cap", "draped bust", "braided hair"),
    _type("Flying Eagle Cent", "cent", 1856, 1858, "flying eagle"),
    _type("Indian Head Cent", "cent", 1859, 1909, "indian head", "indian cent"),
    _type("Lincoln Wheat Cent", "cent", 1909, 1958, "lincoln", "wheat"),
    _type("Lincoln Memorial Cent", "cent", 1959, 2008, "lincoln", "memorial"),
    _type("Two-Cent Piece", "two_cent", 1864, 1873, "two cent", "2 cent"),
    _type("Shield Nickel", "nickel", 1866, 1883, "shield"),
    _type("Liberty Head (V) Nickel", "nickel", 1883, 1913, "liberty head", "v nickel"),
    _type("Buffalo Nickel", "nickel", 1913, 1938, "buffalo", "indian head"),
    _type("Jefferson Nickel", "nickel", 1938, 2003, "jefferson"),
    _type("Seated Liberty Dime", "dime", 1837, 1891, "seated"),
    _type("Barber Dime", "dime", 1892, 1916, "barber"),
    _type("Mercury Dime", "dime", 1916, 1945, "mercury", "winged liberty"),
    _type("Roosevelt Dime", "dime", 1946, 2030, "roosevelt"),
    _type("Seated Liberty Quarter", "quarter", 1838, 1891, "seated"),
    _type("Barber Quarter", "quarter", 1892, 1916, "barber"),
    _type("Standing Liberty Quarter", "quarter", 1916, 1930, "standing liberty"),
    _type("Washington Quarter", "quarter", 1932, 1998, "washington"),
    _type("Seated Liberty Half Dollar", "half_dollar", 1839, 1891, "seated"),
    _type("Barber Half Dollar", "half_dollar", 1892, 1915, "barber"),
    _type("Walking Liberty Half Dollar", "half_dollar", 1916, 1947, "walking liberty"),
    _type("Franklin Half Dollar", "half_dollar", 1948, 1963, "franklin"),
    _type("Kennedy Half Dollar", "half_dollar", 1964, 2030, "kennedy"),
    _type("Seated Liberty Dollar", "dollar", 1840, 1873, "seated"),
    _type("Trade Dollar", "dollar", 1873, 1885, "trade dollar", key=True),
    _type("Morgan Dollar", "dollar", 1878, 1921, "morgan"),
    _type("Peace Dollar", "dollar", 1921, 1935, "peace"),
    _type("Eisenhower Dollar", "dollar", 1971, 1978, "eisenhower", "ike"),
    _type("Susan B. Anthony Dollar", "dollar", 1979, 1999, "anthony", "sba"),
    _type("Sacagawea / Native American Dollar", "dollar", 2000, 2030, "sacagawea", "native american"),
]

# ---------------------------------------------------------------------------
# US Small-Size Type Notes
# ---------------------------------------------------------------------------
_PAPER_BASE = {"category": "PAPER"}


def _note(label: str, denom: str, lo: int, hi: int, *keywords: str, key: bool = False) -> SlotSpec:
    return (
        label,
        {**_PAPER_BASE, "denomination": denom, "year_min": lo, "year_max": hi, "keywords_any": list(keywords)},
        KEY_WEIGHT if key else 1.0,
        key,
    )


_TYPE_NOTES: list[SlotSpec] = [
    _note("$1 Silver Certificate (1928)", "$1", 1928, 1928, "silver certificate", key=True),
    _note("$1 Silver Certificate (1935)", "$1", 1935, 1935, "silver certificate"),
    _note("$1 Silver Certificate (1957)", "$1", 1957, 1957, "silver certificate"),
    _note("$1 Federal Reserve Note (1963)", "$1", 1963, 1969, "federal reserve"),
    _note("$2 Legal Tender (1928)", "$2", 1928, 1928, "legal tender", "united states note"),
    _note("$2 United States Note (1953)", "$2", 1953, 1953, "legal tender", "united states note"),
    _note("$2 United States Note (1963)", "$2", 1963, 1963, "legal tender", "united states note"),
    _note("$5 Legal Tender (1928)", "$5", 1928, 1928, "legal tender", "united states note"),
    _note("$5 Silver Certificate (1934)", "$5", 1934, 1934, "silver certificate"),
    _note("$5 United States Note (1953)", "$5", 1953, 1953, "legal tender", "united states note"),
    _note("$5 United States Note (1963)", "$5", 1963, 1963, "legal tender", "united states note"),
    _note("$10 Silver Certificate (1933/1934)", "$10", 1933, 1934, "silver certificate", key=True),
    _note("$10 Silver Certificate (1953)", "$10", 1953, 1953, "silver certificate"),
    _note("$10 Federal Reserve Note (1950)", "$10", 1950, 1969, "federal reserve"),
    _note("$10 Hawaii / North Africa Emergency Note (1934A)", "$10", 1934, 1934, "hawaii", "north africa"),
    _note("$20 Federal Reserve Note (1928)", "$20", 1928, 1928, "federal reserve"),
    _note("$20 Federal Reserve Note (1950)", "$20", 1950, 1969, "federal reserve"),
    _note("$50 Federal Reserve Note (1928)", "$50", 1928, 1928, "federal reserve"),
    _note("$100 Federal Reserve Note (1928)", "$100", 1928, 1928, "federal reserve"),
    _note("$100 Federal Reserve Note (1950)", "$100", 1950, 1969, "federal reserve"),
]

# ---------------------------------------------------------------------------
# Pokemon Base Set (102 cards)
# ---------------------------------------------------------------------------
_POKEMON_BASE_NAMES = [
    "Alakazam", "Blastoise", "Chansey", "Charizard", "Clefairy", "Gyarados", "Hitmonchan", "Machamp",
    "Magneton", "Mewtwo", "Nidoking", "Ninetales", "Poliwrath", "Raichu", "Venusaur", "Zapdos",
    "Beedrill", "Dragonair", "Dugtrio", "Electabuzz", "Electrode", "Pidgeotto", "Arcanine", "Charmeleon",
    "Dewgong", "Dratini", "Farfetch'd", "Growlithe", "Haunter", "Ivysaur", "Jynx", "Kadabra", "Kakuna",
    "Machoke", "Magikarp", "Magmar", "Nidorino", "Poliwhirl", "Porygon", "Raticate", "Seel", "Wartortle",
    "Abra", "Bulbasaur", "Caterpie", "Charmander", "Diglett", "Doduo", "Drowzee", "Gastly", "Koffing",
    "Machop", "Magnemite", "Metapod", "Nidoran M", "Onix", "Pidgey", "Pikachu", "Poliwag", "Ponyta",
    "Rattata", "Sandshrew", "Squirtle", "Starmie", "Staryu", "Tangela", "Voltorb", "Vulpix", "Weedle",
    "Clefairy Doll", "Computer Search", "Devolution Spray", "Impostor Professor Oak", "Item Finder", "Lass",
    "Pokemon Breeder", "Pokemon Trader", "Scoop Up", "Super Energy Removal", "Defender", "Energy Retrieval",
    "Full Heal", "Maintenance", "PlusPower", "Pokemon Center", "Pokemon Flute", "Pokedex", "Professor Oak",
    "Revive", "Super Potion", "Bill", "Energy Removal", "Gust of Wind", "Potion", "Switch",
    "Double Colorless Energy", "Fighting Energy", "Fire Energy", "Grass Energy", "Lightning Energy",
    "Psychic Energy", "Water Energy",
]


def _pokemon_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for idx, name in enumerate(_POKEMON_BASE_NAMES, start=1):
        holo = idx <= 16
        weight = 2.0 if name == "Charizard" else (KEY_WEIGHT if holo else 1.0)
        slots.append(
            (
                f"#{idx} {name}",
                {
                    "category": "CARD",
                    "card_set": "Base Set",
                    "card_number": str(idx),
                    "keywords_any": [name.lower()],
                },
                weight,
                holo,
            )
        )
    return slots


TEMPLATES: list[TemplateSpec] = [
    {
        "slug": "dansco-7070-us-type-set",
        "name": "Dansco 7070 US Type Set",
        "category": "COIN",
        "description": "Classic Dansco 7070 album of United States type coins from cents to dollars.",
        "slots": _DANSCO_7070,
    },
    {
        "slug": "morgan-dollars",
        "name": "Morgan Dollars",
        "category": "COIN",
        "description": "Complete Morgan silver dollar date and mint-mark set, 1878-1904 and 1921.",
        "slots": _morgan_slots(),
    },
    {
        "slug": "lincoln-cents",
        "name": "Lincoln Cents",
        "category": "COIN",
        "description": "Lincoln Wheat cent date and mint-mark set, 1909-1958.",
        "slots": _lincoln_slots(),
    },
    {
        "slug": "american-silver-eagles",
        "name": "American Silver Eagles",
        "category": "COIN",
        "description": "American Silver Eagle bullion coins by year, 1986-2025.",
        "slots": _ase_slots(),
    },
    {
        "slug": "us-type-notes",
        "name": "US Small-Size Type Notes",
        "category": "PAPER",
        "description": "US small-size type notes: Silver Certificates, Legal Tender and Federal Reserve Notes.",
        "slots": _TYPE_NOTES,
    },
    {
        "slug": "pokemon-base-set",
        "name": "Pokémon Base Set",
        "category": "CARD",
        "description": "All 102 cards of the 1999 Pokémon Base Set.",
        "slots": _pokemon_slots(),
    },
]
