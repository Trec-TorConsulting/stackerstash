"""Canonical flagship registry templates (pure data; seeded idempotently by `seed_registry_templates`).

Each slot is ``(label, match_criteria, weight, is_key_date)``. Supported criteria keys (see
``engine.slot_matches``): ``year``, ``year_min``, ``year_max``, ``mint_mark``, ``denomination``,
``keywords_any``, ``card_set``, ``card_number``.
"""

from __future__ import annotations

from typing import Any

from .seed_catalog import EXPANDED_TEMPLATES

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
# American Silver Eagles (1986-2026)
# ---------------------------------------------------------------------------
def _ase_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for year in range(1986, 2027):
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
    # Half Cents (4)
    _type("Liberty Cap Half Cent (1793-1797)", "half_cent", 1793, 1797, "liberty cap", "half cent", key=True),
    _type("Draped Bust Half Cent (1800-1808)", "half_cent", 1800, 1808, "draped bust", "half cent"),
    _type("Classic Head Half Cent (1809-1836)", "half_cent", 1809, 1836, "classic head", "half cent"),
    _type("Braided Hair Half Cent (1840-1857)", "half_cent", 1840, 1857, "braided hair", "half cent"),
    # Large Cents (5)
    _type("Flowing Hair / Chain Large Cent (1793)", "cent", 1793, 1793, "flowing hair", "chain cent", "wreath cent", key=True),
    _type("Liberty Cap Large Cent (1793-1796)", "cent", 1793, 1796, "liberty cap", "large cent", key=True),
    _type("Draped Bust Large Cent (1796-1807)", "cent", 1796, 1807, "draped bust", "large cent"),
    _type("Classic Head Large Cent (1808-1814)", "cent", 1808, 1814, "classic head", "large cent"),
    _type("Coronet / Braided Hair Large Cent (1816-1857)", "cent", 1816, 1857, "coronet", "braided hair", "large cent"),
    # Small Cents (9)
    _type("Flying Eagle Cent (1856-1858)", "cent", 1856, 1858, "flying eagle"),
    _type("Indian Head Cent — Copper-Nickel (1859)", "cent", 1859, 1859, "indian head", "indian cent"),
    _type("Indian Head Cent — CN Oak Wreath (1860-1864)", "cent", 1860, 1864, "indian head", "indian cent"),
    _type("Indian Head Cent — Bronze (1864-1909)", "cent", 1864, 1909, "indian head", "indian cent"),
    _type("Lincoln Wheat Cent — VDB (1909)", "cent", 1909, 1909, "lincoln", "vdb"),
    _type("Lincoln Wheat Cent — Bronze (1909-1958)", "cent", 1909, 1958, "lincoln", "wheat"),
    _type("Lincoln Cent — Wartime Steel (1943)", "cent", 1943, 1943, "lincoln", "steel"),
    _type("Lincoln Memorial Cent — Bronze (1959-1982)", "cent", 1959, 1982, "lincoln", "memorial"),
    _type("Lincoln Memorial / Shield Cent — Zinc (1982-Present)", "cent", 1982, 2030, "lincoln", "shield", "memorial"),
    # Two-Cent & Three-Cent Pieces (3)
    _type("Two-Cent Piece (1864-1873)", "two_cent", 1864, 1873, "two cent", "2 cent"),
    _type("Three-Cent Silver (1851-1873)", "three_cent", 1851, 1873, "three cent silver", "trime"),
    _type("Three-Cent Nickel (1865-1889)", "three_cent", 1865, 1889, "three cent nickel"),
    # Half Dimes (4)
    _type("Capped Bust Half Dime (1829-1837)", "half_dime", 1829, 1837, "capped bust", "half dime"),
    _type("Seated Liberty Half Dime — Stars (1838-1853)", "half_dime", 1838, 1853, "seated", "half dime"),
    _type("Seated Liberty Half Dime — Arrows (1853-1855)", "half_dime", 1853, 1855, "seated", "arrows", "half dime"),
    _type("Seated Liberty Half Dime — Legend (1860-1873)", "half_dime", 1860, 1873, "seated", "legend", "half dime"),
    # Nickels (8)
    _type("Shield Nickel — With Rays (1866-1867)", "nickel", 1866, 1867, "shield", "rays"),
    _type("Shield Nickel — No Rays (1867-1883)", "nickel", 1867, 1883, "shield"),
    _type("Liberty Head (V) Nickel — No Cents (1883)", "nickel", 1883, 1883, "liberty head", "v nickel", "no cents"),
    _type("Liberty Head (V) Nickel — With Cents (1883-1913)", "nickel", 1883, 1913, "liberty head", "v nickel"),
    _type("Buffalo Nickel — Type 1 Raised Mound (1913)", "nickel", 1913, 1913, "buffalo", "type 1"),
    _type("Buffalo Nickel — Type 2 Recessed (1913-1938)", "nickel", 1913, 1938, "buffalo"),
    _type("Jefferson Nickel — Wartime Silver (1942-1945)", "nickel", 1942, 1945, "jefferson", "war nickel"),
    _type("Jefferson Nickel — Cupronickel (1938-Present)", "nickel", 1938, 2030, "jefferson"),
    # Dimes (8)
    _type("Draped Bust Dime (1796-1807)", "dime", 1796, 1807, "draped bust", key=True),
    _type("Capped Bust Dime (1809-1837)", "dime", 1809, 1837, "capped bust"),
    _type("Seated Liberty Dime — Stars (1838-1860)", "dime", 1838, 1860, "seated"),
    _type("Seated Liberty Dime — Arrows (1853-1855)", "dime", 1853, 1855, "seated", "arrows"),
    _type("Seated Liberty Dime — Legend (1860-1891)", "dime", 1860, 1891, "seated", "legend"),
    _type("Barber Dime (1892-1916)", "dime", 1892, 1916, "barber"),
    _type("Mercury Dime (1916-1945)", "dime", 1916, 1945, "mercury", "winged liberty"),
    _type("Roosevelt Dime — Silver (1946-1964)", "dime", 1946, 1964, "roosevelt"),
    # Twenty-Cent Piece (1)
    _type("Twenty-Cent Piece (1875-1878)", "twenty_cent", 1875, 1878, "twenty cent", "20 cent", key=True),
    # Quarters (11)
    _type("Capped Bust Quarter — Large (1815-1828)", "quarter", 1815, 1828, "capped bust", key=True),
    _type("Capped Bust Quarter — Reduced (1831-1838)", "quarter", 1831, 1838, "capped bust"),
    _type("Seated Liberty Quarter — No Motto (1838-1865)", "quarter", 1838, 1865, "seated"),
    _type("Seated Liberty Quarter — Arrows & Rays (1853)", "quarter", 1853, 1853, "seated", "rays"),
    _type("Seated Liberty Quarter — With Motto (1866-1891)", "quarter", 1866, 1891, "seated", "motto"),
    _type("Barber Quarter (1892-1916)", "quarter", 1892, 1916, "barber"),
    _type("Standing Liberty Quarter — Type 1 (1916-1917)", "quarter", 1916, 1917, "standing liberty", "type 1", key=True),
    _type("Standing Liberty Quarter — Type 2 (1917-1930)", "quarter", 1917, 1930, "standing liberty"),
    _type("Washington Quarter — Silver (1932-1964)", "quarter", 1932, 1964, "washington"),
    _type("Washington Quarter — Clad (1965-1998)", "quarter", 1965, 1998, "washington"),
    _type("Washington State / ATB Quarter (1999-Present)", "quarter", 1999, 2030, "state quarter", "atb", "washington"),
    # Half Dollars (10)
    _type("Draped Bust Half Dollar (1801-1807)", "half_dollar", 1801, 1807, "draped bust", key=True),
    _type("Capped Bust Half Dollar — Lettered Edge (1807-1836)", "half_dollar", 1807, 1836, "capped bust"),
    _type("Capped Bust Half Dollar — Reeded Edge (1836-1839)", "half_dollar", 1836, 1839, "capped bust", "reeded"),
    _type("Seated Liberty Half Dollar — No Motto (1839-1866)", "half_dollar", 1839, 1866, "seated"),
    _type("Seated Liberty Half Dollar — Arrows (1853-1855)", "half_dollar", 1853, 1855, "seated", "arrows"),
    _type("Seated Liberty Half Dollar — With Motto (1866-1891)", "half_dollar", 1866, 1891, "seated", "motto"),
    _type("Barber Half Dollar (1892-1915)", "half_dollar", 1892, 1915, "barber"),
    _type("Walking Liberty Half Dollar (1916-1947)", "half_dollar", 1916, 1947, "walking liberty"),
    _type("Franklin Half Dollar (1948-1963)", "half_dollar", 1948, 1963, "franklin"),
    _type("Kennedy Half Dollar — Silver / Clad (1964-Present)", "half_dollar", 1964, 2030, "kennedy"),
    # Dollars (9)
    _type("Draped Bust Dollar (1795-1803)", "dollar", 1795, 1803, "draped bust", key=True),
    _type("Seated Liberty Dollar — No Motto (1840-1865)", "dollar", 1840, 1865, "seated", key=True),
    _type("Seated Liberty Dollar — With Motto (1866-1873)", "dollar", 1866, 1873, "seated", "motto", key=True),
    _type("Trade Dollar (1873-1885)", "dollar", 1873, 1885, "trade dollar", key=True),
    _type("Morgan Dollar (1878-1921)", "dollar", 1878, 1921, "morgan"),
    _type("Peace Dollar (1921-1935)", "dollar", 1921, 1935, "peace"),
    _type("Eisenhower Dollar (1971-1978)", "dollar", 1971, 1978, "eisenhower", "ike"),
    _type("Susan B. Anthony Dollar (1979-1999)", "dollar", 1979, 1999, "anthony", "sba"),
    _type("Sacagawea / Native American Dollar (2000-Present)", "dollar", 2000, 2030, "sacagawea", "native american"),
    # Modern & Commemorative Issues (4) -> Total = 76 core slots
    _type("Roosevelt Dime — Clad (1965-Present)", "dime", 1965, 2030, "roosevelt"),
    _type("Washington Bicentennial Quarter (1976)", "quarter", 1976, 1976, "bicentennial", "quarter"),
    _type("Kennedy Bicentennial Half Dollar (1976)", "half_dollar", 1976, 1976, "bicentennial", "half"),
    _type("American Silver Eagle (1986-Present)", "dollar", 1986, 2030, "silver eagle", "american eagle"),
]


def _lincoln_whitman_slots(start_year: int, end_year: int) -> list[SlotSpec]:
    base = {"denomination": "cent", "keywords_any": ["lincoln", "wheat", "memorial"]}
    slots: list[SlotSpec] = []
    if start_year <= 1909 <= end_year:
        slots.extend([
            ("1909 VDB Lincoln Cent", {**base, "year": 1909, "mint_mark": "P", "keywords_any": ["vdb"]}, 1.0, False),
            ("1909-S VDB Lincoln Cent", {**base, "year": 1909, "mint_mark": "S", "keywords_any": ["vdb"]}, 2.0, True),
            ("1909 Lincoln Cent", {**base, "year": 1909, "mint_mark": "P", "exclude_keywords": ["vdb"]}, 1.0, False),
            ("1909-S Lincoln Cent", {**base, "year": 1909, "mint_mark": "S", "exclude_keywords": ["vdb"]}, KEY_WEIGHT, True),
        ])
    for year in range(max(1910, start_year), end_year + 1):
        if year in _LINCOLN_MINTS:
            mints = _LINCOLN_MINTS[year]
        elif year <= 1964:
            mints = ("P", "D") if year in (1956, 1957, 1958, 1959, 1960, 1961, 1962, 1963, 1964) else ("P", "D", "S")
        elif 1965 <= year <= 1967:
            mints = ("P",)
        else:
            mints = ("P", "D", "S")
        for mint in mints:
            key = (year, mint) in _LINCOLN_KEYS
            label = f"{year}-{mint} Lincoln Cent" if mint != "P" else f"{year} Lincoln Cent"
            slots.append((label, {**base, "year": year, "mint_mark": mint}, KEY_WEIGHT if key else 1.0, key))
    return slots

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
        "subcategory": "US_TYPE",
        "description": "Classic Dansco 7070 album of United States type coins from cents to dollars.",
        "slots": _DANSCO_7070,
    },
    {
        "slug": "morgan-dollars",
        "name": "Morgan Dollars",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "Complete Morgan silver dollar date and mint-mark set, 1878-1904 and 1921.",
        "slots": _morgan_slots(),
    },
    {
        "slug": "lincoln-cents",
        "name": "Lincoln Cents",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Lincoln Wheat cent date and mint-mark set, 1909-1958.",
        "slots": _lincoln_slots(),
    },
    {
        "slug": "lincoln-cents-whitman-1",
        "name": "Lincoln Cents Whitman Folder #1 (1909–1940)",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Classic Whitman #1 Lincoln Wheat Cent album folder, 1909-1940.",
        "slots": _lincoln_whitman_slots(1909, 1940),
    },
    {
        "slug": "lincoln-cents-whitman-2",
        "name": "Lincoln Cents Whitman Folder #2 (1941–1974)",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Classic Whitman #2 Lincoln Cent album folder, 1941-1974.",
        "slots": _lincoln_whitman_slots(1941, 1974),
    },
    {
        "slug": "american-silver-eagles",
        "name": "American Silver Eagles",
        "category": "COIN",
        "subcategory": "BULLION",
        "description": "American Silver Eagle bullion coins by year, 1986-2026.",
        "slots": _ase_slots(),
    },
    {
        "slug": "us-type-notes",
        "name": "US Small-Size Type Notes",
        "category": "PAPER",
        "subcategory": "CURRENCY",
        "description": "US small-size type notes: Silver Certificates, Legal Tender and Federal Reserve Notes.",
        "slots": _TYPE_NOTES,
    },
    {
        "slug": "pokemon-base-set",
        "name": "Pokémon Base Set",
        "category": "CARD",
        "subcategory": "CARDS",
        "description": "All 102 cards of the 1999 Pokémon Base Set.",
        "slots": _pokemon_slots(),
    },
    *EXPANDED_TEMPLATES,
]
