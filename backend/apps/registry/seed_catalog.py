"""Expanded official registry album templates across all U.S. denominations, bullion, currency, world, and cards."""

from __future__ import annotations

from typing import Any

SlotSpec = tuple[str, dict[str, Any], float, bool]
TemplateSpec = dict[str, Any]

KEY_WEIGHT = 1.5


def _coin_range(
    series_label: str,
    denom: str,
    mints_by_year: dict[int, tuple[str, ...]],
    keywords: list[str],
    keys: set[tuple[int, str]] | None = None,
    semi_keys: set[tuple[int, str]] | None = None,
) -> list[SlotSpec]:
    key_set = keys or set()
    semi_set = semi_keys or set()
    slots: list[SlotSpec] = []
    for year in sorted(mints_by_year):
        for mint in mints_by_year[year]:
            is_key = (year, mint) in key_set
            is_semi = (year, mint) in semi_set
            tier = "KEY_DATE" if is_key else ("SEMI_KEY" if is_semi else "COMMON")
            weight = KEY_WEIGHT if is_key else (1.25 if is_semi else 1.0)
            label = f"{year}-{mint} {series_label}" if mint != "P" else f"{year} {series_label}"
            criteria: dict[str, Any] = {
                "year": year,
                "mint_mark": mint,
                "denomination": denom,
                "keywords_any": keywords,
                "slot_tier": tier,
            }
            slots.append((label, criteria, weight, is_key or is_semi))
    return slots


def _type_slot(
    label: str,
    denom: str,
    lo: int,
    hi: int,
    *keywords: str,
    key: bool = False,
    category: str = "COIN",
) -> SlotSpec:
    criteria: dict[str, Any] = {
        "denomination": denom,
        "year_min": lo,
        "year_max": hi,
        "keywords_any": list(keywords),
        "slot_tier": "KEY_DATE" if key else "COMMON",
    }
    if category != "COIN":
        criteria["category"] = category
    return (label, criteria, KEY_WEIGHT if key else 1.0, key)


def _annual_bullion(
    label: str,
    start_year: int,
    end_year: int,
    keywords: list[str],
    *,
    keys: set[int] | None = None,
    split_2021: bool = False,
) -> list[SlotSpec]:
    key_set = keys or set()
    slots: list[SlotSpec] = []
    for year in range(start_year, end_year + 1):
        base: dict[str, Any] = {"year": year, "keywords_any": keywords}
        if split_2021 and year == 2021:
            slots.append((f"2021 {label} (Type 1)", {**base, "keywords_any": [*keywords, "type 1"]}, 1.0, False))
            slots.append((f"2021 {label} (Type 2)", {**base, "keywords_any": [*keywords, "type 2"]}, 1.0, False))
            continue
        is_key = year in key_set
        slots.append((f"{year} {label}", {**base, "slot_tier": "KEY_DATE" if is_key else "COMMON"}, KEY_WEIGHT if is_key else 1.0, is_key))
    return slots


# ---------------------------------------------------------------------------
# U.S. Type Sets & Pre-1933 Gold
# ---------------------------------------------------------------------------
_DANSCO_7070_GOLD: list[SlotSpec] = [
    _type_slot("Gold Dollar Type 1 — Liberty Head (1849–1854)", "dollar", 1849, 1854, "gold dollar", "type 1"),
    _type_slot("Gold Dollar Type 2 — Small Indian (1854–1856)", "dollar", 1854, 1856, "gold dollar", "type 2", key=True),
    _type_slot("Gold Dollar Type 3 — Large Indian (1856–1889)", "dollar", 1856, 1889, "gold dollar", "type 3"),
    _type_slot("$2.50 Liberty Head Quarter Eagle (1840–1907)", "gold_2_50", 1840, 1907, "liberty", "quarter eagle"),
    _type_slot("$2.50 Indian Head Quarter Eagle (1908–1929)", "gold_2_50", 1908, 1929, "indian", "quarter eagle"),
    _type_slot("$3 Indian Princess Gold (1854–1889)", "gold_3", 1854, 1889, "indian princess", "$3", key=True),
    _type_slot("$5 Liberty Head Half Eagle — No Motto (1839–1866)", "gold_5", 1839, 1866, "liberty", "half eagle", "no motto"),
    _type_slot("$5 Liberty Head Half Eagle — With Motto (1866–1908)", "gold_5", 1866, 1908, "liberty", "half eagle"),
    _type_slot("$5 Indian Head Half Eagle (1908–1929)", "gold_5", 1908, 1929, "indian", "half eagle"),
    _type_slot("$10 Liberty Head Eagle (1838–1907)", "gold_10", 1838, 1907, "liberty", "eagle"),
    _type_slot("$10 Indian Head Eagle (1907–1933)", "gold_10", 1907, 1933, "indian", "eagle"),
    _type_slot("$20 Liberty / Saint-Gaudens Double Eagle (1850–1933)", "gold_20", 1850, 1933, "double eagle", "saint-gaudens", "liberty"),
]

_CONSTITUTIONAL_90_SILVER: list[SlotSpec] = [
    _type_slot("Barber Dime (1892–1916)", "dime", 1892, 1916, "barber"),
    _type_slot("Mercury Dime (1916–1945)", "dime", 1916, 1945, "mercury", "winged liberty"),
    _type_slot("Roosevelt Dime — 90% Silver (1946–1964)", "dime", 1946, 1964, "roosevelt"),
    _type_slot("Barber Quarter (1892–1916)", "quarter", 1892, 1916, "barber"),
    _type_slot("Standing Liberty Quarter (1916–1930)", "quarter", 1916, 1930, "standing liberty"),
    _type_slot("Washington Quarter — 90% Silver (1932–1964)", "quarter", 1932, 1964, "washington"),
    _type_slot("Barber Half Dollar (1892–1915)", "half_dollar", 1892, 1915, "barber"),
    _type_slot("Walking Liberty Half Dollar (1916–1947)", "half_dollar", 1916, 1947, "walking liberty"),
    _type_slot("Franklin Half Dollar (1948–1963)", "half_dollar", 1948, 1963, "franklin"),
    _type_slot("Kennedy Half Dollar — 90% Silver (1964)", "half_dollar", 1964, 1964, "kennedy"),
    _type_slot("Morgan Dollar (1878–1921)", "dollar", 1878, 1921, "morgan"),
    _type_slot("Peace Dollar (1921–1935)", "dollar", 1921, 1935, "peace"),
    _type_slot("Jefferson War Nickel — 35% Silver (1942–1945)", "nickel", 1942, 1945, "jefferson", "war nickel"),
    _type_slot("Kennedy Half Dollar — 40% Silver (1965–1970)", "half_dollar", 1965, 1970, "kennedy"),
    _type_slot("Eisenhower Dollar — 40% Silver (1971–1976)", "dollar", 1971, 1976, "eisenhower", "ike"),
]


# ---------------------------------------------------------------------------
# U.S. Cents & Early Copper
# ---------------------------------------------------------------------------
_EARLY_COPPER_MINOR: list[SlotSpec] = [
    _type_slot("Liberty Cap Half Cent (1793–1797)", "half_cent", 1793, 1797, "liberty cap", "half cent", key=True),
    _type_slot("Draped Bust Half Cent (1800–1808)", "half_cent", 1800, 1808, "draped bust", "half cent"),
    _type_slot("Classic Head Half Cent (1809–1836)", "half_cent", 1809, 1836, "classic head", "half cent"),
    _type_slot("Braided Hair Half Cent (1840–1857)", "half_cent", 1840, 1857, "braided hair", "half cent"),
    _type_slot("Liberty Cap Large Cent (1793–1796)", "cent", 1793, 1796, "liberty cap", "large cent", key=True),
    _type_slot("Draped Bust Large Cent (1796–1807)", "cent", 1796, 1807, "draped bust", "large cent"),
    _type_slot("Classic Head Large Cent (1808–1814)", "cent", 1808, 1814, "classic head", "large cent"),
    _type_slot("Coronet / Braided Hair Large Cent (1816–1857)", "cent", 1816, 1857, "coronet", "braided hair", "large cent"),
    _type_slot("Two-Cent Piece (1864–1873)", "two_cent", 1864, 1873, "two cent", "2 cent"),
    _type_slot("Three-Cent Silver (1851–1873)", "three_cent", 1851, 1873, "three cent silver", "trime"),
    _type_slot("Three-Cent Nickel (1865–1889)", "three_cent", 1865, 1889, "three cent nickel"),
    _type_slot("Twenty-Cent Piece (1875–1878)", "twenty_cent", 1875, 1878, "twenty cent", "20 cent", key=True),
]


def _indian_head_cent_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = [
        ("1856 Flying Eagle Cent", {"year": 1856, "denomination": "cent", "keywords_any": ["flying eagle"], "slot_tier": "KEY_DATE"}, 2.0, True),
        ("1857 Flying Eagle Cent", {"year": 1857, "denomination": "cent", "keywords_any": ["flying eagle"], "slot_tier": "COMMON"}, 1.0, False),
        ("1858 Flying Eagle Cent (Large Letters)", {"year": 1858, "denomination": "cent", "keywords_any": ["flying eagle", "large letter"], "slot_tier": "COMMON"}, 1.0, False),
        ("1858 Flying Eagle Cent (Small Letters)", {"year": 1858, "denomination": "cent", "keywords_any": ["flying eagle", "small letter"], "slot_tier": "COMMON"}, 1.0, False),
    ]
    for year in range(1859, 1908):
        if year == 1864:
            slots.append(("1864 Indian Head Cent (Copper-Nickel)", {"year": 1864, "denomination": "cent", "keywords_any": ["indian", "copper-nickel", "cn"], "slot_tier": "COMMON"}, 1.0, False))
            slots.append(("1864 Indian Head Cent (Bronze)", {"year": 1864, "denomination": "cent", "keywords_any": ["indian", "bronze"], "slot_tier": "COMMON"}, 1.0, False))
            slots.append(("1864-L Indian Head Cent", {"year": 1864, "denomination": "cent", "keywords_any": ["1864-l", "with l"], "slot_tier": "KEY_DATE"}, KEY_WEIGHT, True))
            continue
        is_key = year == 1877
        is_semi = year in {1861, 1869, 1870, 1871, 1872}
        tier = "KEY_DATE" if is_key else ("SEMI_KEY" if is_semi else "COMMON")
        slots.append((
            f"{year} Indian Head Cent",
            {"year": year, "mint_mark": "P", "denomination": "cent", "keywords_any": ["indian"], "slot_tier": tier},
            2.0 if is_key else (1.25 if is_semi else 1.0),
            is_key or is_semi,
        ))
    slots.extend([
        ("1908 Indian Head Cent", {"year": 1908, "mint_mark": "P", "denomination": "cent", "keywords_any": ["indian"], "slot_tier": "COMMON"}, 1.0, False),
        ("1908-S Indian Head Cent", {"year": 1908, "mint_mark": "S", "denomination": "cent", "keywords_any": ["indian"], "slot_tier": "KEY_DATE"}, KEY_WEIGHT, True),
        ("1909 Indian Head Cent", {"year": 1909, "mint_mark": "P", "denomination": "cent", "keywords_any": ["indian"], "slot_tier": "COMMON"}, 1.0, False),
        ("1909-S Indian Head Cent", {"year": 1909, "mint_mark": "S", "denomination": "cent", "keywords_any": ["indian"], "slot_tier": "KEY_DATE"}, KEY_WEIGHT, True),
    ])
    return slots


def _lincoln_memorial_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1959, 2009):
        if year <= 1964:
            mints[year] = ("P", "D")
        elif year <= 1967:
            mints[year] = ("P",)
        elif year <= 1974:
            mints[year] = ("P", "D", "S")
        else:
            mints[year] = ("P", "D")
    slots = _coin_range(
        "Lincoln Memorial Cent",
        "cent",
        mints,
        ["lincoln", "memorial"],
        keys={(1970, "S"), (1982, "D")},
    )
    for design in ("Birthplace", "Formative Years", "Professional Life", "Presidency"):
        for mint in ("P", "D"):
            label = f"2009-{mint} Lincoln Bicentennial ({design})" if mint != "P" else f"2009 Lincoln Bicentennial ({design})"
            slots.append((
                label,
                {"year": 2009, "mint_mark": mint, "denomination": "cent", "keywords_any": ["lincoln", "bicentennial", design.lower()], "slot_tier": "COMMON"},
                1.0,
                False,
            ))
    return slots


def _lincoln_shield_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {y: ("P", "D") for y in range(2010, 2027)}
    slots = _coin_range("Lincoln Shield Cent", "cent", mints, ["lincoln", "shield"])
    slots.append((
        "2019-W Lincoln Shield Cent",
        {"year": 2019, "mint_mark": "W", "denomination": "cent", "keywords_any": ["lincoln", "shield"], "slot_tier": "KEY_DATE"},
        KEY_WEIGHT,
        True,
    ))
    return slots


# ---------------------------------------------------------------------------
# U.S. Nickels
# ---------------------------------------------------------------------------
def _shield_nickel_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for year in range(1866, 1884):
        if year == 1867:
            slots.append(("1867 Shield Nickel (With Rays)", {"year": 1867, "denomination": "nickel", "keywords_any": ["shield", "rays"], "slot_tier": "SEMI_KEY"}, 1.25, True))
            slots.append(("1867 Shield Nickel (No Rays)", {"year": 1867, "denomination": "nickel", "keywords_any": ["shield"], "exclude_keywords": ["with rays"], "slot_tier": "COMMON"}, 1.0, False))
            continue
        is_key = year in {1877, 1878, 1880}
        slots.append((
            f"{year} Shield Nickel",
            {"year": year, "denomination": "nickel", "keywords_any": ["shield"], "slot_tier": "KEY_DATE" if is_key else "COMMON"},
            KEY_WEIGHT if is_key else 1.0,
            is_key,
        ))
    return slots


def _liberty_v_nickel_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = [
        ("1883 Liberty V Nickel (No Cents)", {"year": 1883, "denomination": "nickel", "keywords_any": ["no cents", "v nickel", "liberty"], "slot_tier": "COMMON"}, 1.0, False),
        ("1883 Liberty V Nickel (With Cents)", {"year": 1883, "denomination": "nickel", "keywords_any": ["with cents", "v nickel", "liberty"], "slot_tier": "COMMON"}, 1.0, False),
    ]
    for year in range(1884, 1912):
        is_key = year in {1885, 1886}
        is_semi = year == 1894
        tier = "KEY_DATE" if is_key else ("SEMI_KEY" if is_semi else "COMMON")
        slots.append((
            f"{year} Liberty V Nickel",
            {"year": year, "mint_mark": "P", "denomination": "nickel", "keywords_any": ["liberty", "v nickel"], "slot_tier": tier},
            KEY_WEIGHT if is_key else (1.25 if is_semi else 1.0),
            is_key or is_semi,
        ))
    for mint in ("P", "D", "S"):
        is_key = mint == "S"
        label = f"1912-{mint} Liberty V Nickel" if mint != "P" else "1912 Liberty V Nickel"
        slots.append((
            label,
            {"year": 1912, "mint_mark": mint, "denomination": "nickel", "keywords_any": ["liberty", "v nickel"], "slot_tier": "KEY_DATE" if is_key else "COMMON"},
            KEY_WEIGHT if is_key else 1.0,
            is_key,
        ))
    return slots


def _buffalo_nickel_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for mint in ("P", "D", "S"):
        suffix = f"-{mint}" if mint != "P" else ""
        slots.append((f"1913{suffix} Buffalo Nickel (Type 1)", {"year": 1913, "mint_mark": mint, "denomination": "nickel", "keywords_any": ["buffalo", "type 1"], "slot_tier": "COMMON"}, 1.0, False))
    for mint in ("P", "D", "S"):
        suffix = f"-{mint}" if mint != "P" else ""
        is_key = mint == "S"
        slots.append((f"1913{suffix} Buffalo Nickel (Type 2)", {"year": 1913, "mint_mark": mint, "denomination": "nickel", "keywords_any": ["buffalo", "type 2"], "slot_tier": "KEY_DATE" if is_key else "COMMON"}, KEY_WEIGHT if is_key else 1.0, is_key))
    mints: dict[int, tuple[str, ...]] = {
        1914: ("P", "D", "S"), 1915: ("P", "D", "S"), 1916: ("P", "D", "S"),
        1917: ("P", "D", "S"), 1918: ("P", "D", "S"), 1919: ("P", "D", "S"),
        1920: ("P", "D", "S"), 1921: ("P", "S"), 1923: ("P", "S"),
        1924: ("P", "D", "S"), 1925: ("P", "D", "S"), 1926: ("P", "D", "S"),
        1927: ("P", "D", "S"), 1928: ("P", "D", "S"), 1929: ("P", "D", "S"),
        1930: ("P", "S"), 1931: ("S",), 1934: ("P", "D"),
        1935: ("P", "D", "S"), 1936: ("P", "D", "S"), 1937: ("P", "D", "S"),
        1938: ("D",),
    }
    slots.extend(_coin_range(
        "Buffalo Nickel",
        "nickel",
        mints,
        ["buffalo", "indian head"],
        keys={(1914, "D"), (1921, "S"), (1924, "S"), (1926, "S"), (1931, "S")},
    ))
    return slots


def _jefferson_war_nickels() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1942: ("P", "S"),
        1943: ("P", "D", "S"),
        1944: ("P", "D", "S"),
        1945: ("P", "D", "S"),
    }
    return _coin_range("Jefferson War Nickel (35% Silver)", "nickel", mints, ["jefferson", "war nickel"])


def _jefferson_classic_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1938, 1965):
        if year == 1942:
            mints[year] = ("P", "D", "S")
        elif year in {1955, 1956, 1957, 1958, 1959, 1960, 1961, 1962, 1963, 1964}:
            mints[year] = ("P", "D")
        elif year == 1950:
            mints[year] = ("P", "D")
        else:
            mints[year] = ("P", "D", "S")
    return _coin_range(
        "Jefferson Nickel",
        "nickel",
        mints,
        ["jefferson"],
        keys={(1938, "D"), (1938, "S"), (1939, "D"), (1939, "S"), (1950, "D")},
    )


def _jefferson_modern_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1965, 2027):
        if year <= 1967:
            mints[year] = ("P",)
        elif year <= 1970:
            mints[year] = ("D", "S")
        else:
            mints[year] = ("P", "D")
    return _coin_range("Jefferson Nickel", "nickel", mints, ["jefferson"])


# ---------------------------------------------------------------------------
# U.S. Dimes
# ---------------------------------------------------------------------------
def _barber_dime_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1892, 1917):
        if year in {1892, 1893, 1894, 1895, 1896, 1897, 1898, 1899, 1900, 1901, 1902, 1903, 1904}:
            mints[year] = ("P", "O", "S")
        elif year == 1905:
            mints[year] = ("P", "O", "S")
        elif year in {1906, 1907, 1908, 1909}:
            mints[year] = ("P", "D", "O", "S")
        elif year in {1910, 1911, 1912, 1914}:
            mints[year] = ("P", "D", "S")
        elif year in {1913, 1915, 1916}:
            mints[year] = ("P", "S")
    return _coin_range(
        "Barber Dime",
        "dime",
        mints,
        ["barber"],
        keys={(1894, "S"), (1895, "O"), (1896, "O"), (1896, "S"), (1901, "S"), (1903, "S"), (1913, "S")},
    )


def _mercury_dime_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1916: ("P", "D", "S"), 1917: ("P", "D", "S"), 1918: ("P", "D", "S"),
        1919: ("P", "D", "S"), 1920: ("P", "D", "S"), 1921: ("P", "D"),
        1923: ("P", "S"), 1924: ("P", "D", "S"), 1925: ("P", "D", "S"),
        1926: ("P", "D", "S"), 1927: ("P", "D", "S"), 1928: ("P", "D", "S"),
        1929: ("P", "D", "S"), 1930: ("P", "S"), 1931: ("P", "D", "S"),
        1934: ("P", "D"), 1935: ("P", "D", "S"), 1936: ("P", "D", "S"),
        1937: ("P", "D", "S"), 1938: ("P", "D", "S"), 1939: ("P", "D", "S"),
        1940: ("P", "D", "S"), 1941: ("P", "D", "S"), 1942: ("P", "D", "S"),
        1943: ("P", "D", "S"), 1944: ("P", "D", "S"), 1945: ("P", "D", "S"),
    }
    return _coin_range(
        "Mercury Dime",
        "dime",
        mints,
        ["mercury", "winged liberty"],
        keys={(1916, "D"), (1921, "P"), (1921, "D")},
        semi_keys={(1926, "S"), (1931, "D"), (1931, "S")},
    )


def _roosevelt_silver_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1946, 1965):
        mints[year] = ("P", "D") if year >= 1956 else ("P", "D", "S")
    return _coin_range(
        "Roosevelt Dime (90% Silver)",
        "dime",
        mints,
        ["roosevelt"],
        semi_keys={(1949, "S"), (1955, "P"), (1955, "D"), (1955, "S")},
    )


def _roosevelt_clad_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1965, 2027):
        mints[year] = ("P",) if year <= 1967 else ("P", "D")
    slots = _coin_range("Roosevelt Dime (Clad)", "dime", mints, ["roosevelt"])
    slots.append((
        "1996-W Roosevelt Dime",
        {"year": 1996, "mint_mark": "W", "denomination": "dime", "keywords_any": ["roosevelt"], "slot_tier": "KEY_DATE"},
        KEY_WEIGHT,
        True,
    ))
    return slots


# ---------------------------------------------------------------------------
# U.S. Quarters
# ---------------------------------------------------------------------------
def _barber_quarter_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1892, 1917):
        if year <= 1904:
            mints[year] = ("P", "O", "S")
        elif year == 1905:
            mints[year] = ("P", "O", "S")
        elif year in {1906, 1907, 1908, 1909}:
            mints[year] = ("P", "D", "O", "S")
        elif year in {1910, 1911, 1912, 1914, 1915}:
            mints[year] = ("P", "D", "S") if year != 1910 else ("P", "D")
        elif year == 1913:
            mints[year] = ("P", "D", "S")
        elif year == 1916:
            mints[year] = ("P", "D")
    return _coin_range(
        "Barber Quarter",
        "quarter",
        mints,
        ["barber"],
        keys={(1896, "S"), (1901, "S"), (1913, "S")},
    )


def _slq_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = [
        ("1916 Standing Liberty Quarter", {"year": 1916, "mint_mark": "P", "denomination": "quarter", "keywords_any": ["standing liberty"], "slot_tier": "KEY_DATE"}, 2.0, True),
    ]
    for mint in ("P", "D", "S"):
        suffix = f"-{mint}" if mint != "P" else ""
        slots.append((f"1917{suffix} Standing Liberty Quarter (Type 1)", {"year": 1917, "mint_mark": mint, "denomination": "quarter", "keywords_any": ["standing liberty", "type 1"], "slot_tier": "COMMON"}, 1.0, False))
    for mint in ("P", "D", "S"):
        suffix = f"-{mint}" if mint != "P" else ""
        slots.append((f"1917{suffix} Standing Liberty Quarter (Type 2)", {"year": 1917, "mint_mark": mint, "denomination": "quarter", "keywords_any": ["standing liberty", "type 2"], "slot_tier": "COMMON"}, 1.0, False))
    mints: dict[int, tuple[str, ...]] = {
        1918: ("P", "D", "S"), 1919: ("P", "D", "S"), 1920: ("P", "D", "S"),
        1921: ("P",), 1923: ("P", "S"), 1924: ("P", "D", "S"),
        1925: ("P",), 1926: ("P", "D", "S"), 1927: ("P", "D", "S"),
        1928: ("P", "D", "S"), 1929: ("P", "D", "S"), 1930: ("P", "S"),
    }
    slots.extend(_coin_range(
        "Standing Liberty Quarter",
        "quarter",
        mints,
        ["standing liberty"],
        keys={(1921, "P"), (1923, "S"), (1927, "S")},
    ))
    return slots


def _washington_silver_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1932, 1965):
        if year == 1933:
            continue
        if year in {1934, 1938, 1940}:
            mints[year] = ("P", "D") if year == 1934 else ("P", "S") if year == 1938 else ("P", "D", "S")
        elif year in {1936, 1937, 1939}:
            mints[year] = ("P", "D", "S")
        elif year == 1955:
            mints[year] = ("P", "D")
        elif year >= 1956:
            mints[year] = ("P", "D")
        else:
            mints[year] = ("P", "D", "S")
    return _coin_range(
        "Washington Quarter (90% Silver)",
        "quarter",
        mints,
        ["washington"],
        keys={(1932, "D"), (1932, "S")},
        semi_keys={(1936, "D"), (1940, "D")},
    )


def _washington_clad_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1965, 1999):
        if year == 1975:
            continue
        mints[year] = ("P",) if year <= 1967 else ("P", "D")
    return _coin_range("Washington Quarter (Clad)", "quarter", mints, ["washington"])


_STATES_AND_TERRITORIES: list[tuple[int, str]] = [
    (1999, "Delaware"), (1999, "Pennsylvania"), (1999, "New Jersey"), (1999, "Georgia"), (1999, "Connecticut"),
    (2000, "Massachusetts"), (2000, "Maryland"), (2000, "South Carolina"), (2000, "New Hampshire"), (2000, "Virginia"),
    (2001, "New York"), (2001, "North Carolina"), (2001, "Rhode Island"), (2001, "Vermont"), (2001, "Kentucky"),
    (2002, "Tennessee"), (2002, "Ohio"), (2002, "Louisiana"), (2002, "Indiana"), (2002, "Mississippi"),
    (2003, "Illinois"), (2003, "Alabama"), (2003, "Maine"), (2003, "Missouri"), (2003, "Arkansas"),
    (2004, "Michigan"), (2004, "Florida"), (2004, "Texas"), (2004, "Iowa"), (2004, "Wisconsin"),
    (2005, "California"), (2005, "Minnesota"), (2005, "Oregon"), (2005, "Kansas"), (2005, "West Virginia"),
    (2006, "Nevada"), (2006, "Nebraska"), (2006, "Colorado"), (2006, "North Dakota"), (2006, "South Dakota"),
    (2007, "Montana"), (2007, "Washington"), (2007, "Idaho"), (2007, "Wyoming"), (2007, "Utah"),
    (2008, "Oklahoma"), (2008, "New Mexico"), (2008, "Arizona"), (2008, "Alaska"), (2008, "Hawaii"),
    (2009, "District of Columbia"), (2009, "Puerto Rico"), (2009, "Guam"), (2009, "American Samoa"),
    (2009, "U.S. Virgin Islands"), (2009, "Northern Mariana Islands"),
]


def _state_quarters_slots() -> list[SlotSpec]:
    return [
        (
            f"{year} {name} Quarter",
            {"year": year, "denomination": "quarter", "keywords_any": [name.lower()], "slot_tier": "COMMON"},
            1.0,
            False,
        )
        for year, name in _STATES_AND_TERRITORIES
    ]


_ATB_PARKS: list[tuple[int, str]] = [
    (2010, "Hot Springs"), (2010, "Yellowstone"), (2010, "Yosemite"), (2010, "Grand Canyon"), (2010, "Mount Hood"),
    (2011, "Gettysburg"), (2011, "Glacier"), (2011, "Olympic"), (2011, "Vicksburg"), (2011, "Chickasaw"),
    (2012, "El Yunque"), (2012, "Chaco Culture"), (2012, "Acadia"), (2012, "Hawai'i Volcanoes"), (2012, "Denali"),
    (2013, "White Mountain"), (2013, "Perry's Victory"), (2013, "Great Basin"), (2013, "Fort McHenry"), (2013, "Mount Rushmore"),
    (2014, "Great Smoky Mountains"), (2014, "Shenandoah"), (2014, "Arches"), (2014, "Great Sand Dunes"), (2014, "Everglades"),
    (2015, "Homestead"), (2015, "Kisatchie"), (2015, "Blue Ridge Parkway"), (2015, "Bombay Hook"), (2015, "Saratoga"),
    (2016, "Shawnee"), (2016, "Cumberland Gap"), (2016, "Harpers Ferry"), (2016, "Theodore Roosevelt"), (2016, "Fort Moultrie"),
    (2017, "Effigy Mounds"), (2017, "Frederick Douglass"), (2017, "Ozark"), (2017, "Ellis Island"), (2017, "George Rogers Clark"),
    (2018, "Pictured Rocks"), (2018, "Apostle Islands"), (2018, "Voyageurs"), (2018, "Cumberland Island"), (2018, "Block Island"),
    (2019, "Lowell"), (2019, "American Memorial Park"), (2019, "War in the Pacific"), (2019, "San Antonio Missions"), (2019, "Frank Church"),
    (2020, "National Park of American Samoa"), (2020, "Weir Farm"), (2020, "Salt River Bay"), (2020, "Marsh-Billings-Rockefeller"), (2020, "Tallgrass Prairie"),
    (2021, "Tuskegee Airmen"),
]


def _atb_quarters_slots() -> list[SlotSpec]:
    slots: list[SlotSpec] = []
    for year, park in _ATB_PARKS:
        slots.append((
            f"{year} {park} Quarter",
            {"year": year, "denomination": "quarter", "keywords_any": [park.lower()], "slot_tier": "COMMON"},
            1.0,
            False,
        ))
    for year, park in _ATB_PARKS:
        if year in {2019, 2020}:
            slots.append((
                f"{year}-W {park} Quarter",
                {"year": year, "mint_mark": "W", "denomination": "quarter", "keywords_any": [park.lower()], "slot_tier": "KEY_DATE"},
                KEY_WEIGHT,
                True,
            ))
    return slots


_AWQ_AND_2026: list[tuple[int, str]] = [
    (2022, "Maya Angelou"), (2022, "Sally Ride"), (2022, "Wilma Mankiller"), (2022, "Nina Otero-Warren"), (2022, "Anna May Wong"),
    (2023, "Bessie Coleman"), (2023, "Edith Kanaka'ole"), (2023, "Eleanor Roosevelt"), (2023, "Jovita Idar"), (2023, "Maria Tallchief"),
    (2024, "Pauli Murray"), (2024, "Patsy Takemoto Mink"), (2024, "Mary Edwards Walker"), (2024, "Celia Cruz"), (2024, "Zitkala-Sa"),
    (2025, "Ida B. Wells"), (2025, "Juliette Gordon Low"), (2025, "Vera Rubin"), (2025, "Stacey Park Milbern"), (2025, "Althea Gibson"),
    (2026, "Mayflower Compact"), (2026, "Revolutionary War"), (2026, "Declaration of Independence"), (2026, "U.S. Constitution"), (2026, "Gettysburg Address"),
]


def _awq_slots() -> list[SlotSpec]:
    return [
        (
            f"{year} {name} Quarter",
            {"year": year, "denomination": "quarter", "keywords_any": [name.lower()], "slot_tier": "COMMON"},
            1.0,
            False,
        )
        for year, name in _AWQ_AND_2026
    ]


# ---------------------------------------------------------------------------
# U.S. Half Dollars
# ---------------------------------------------------------------------------
def _barber_half_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1892, 1916):
        if year <= 1905:
            mints[year] = ("P", "O", "S")
        elif year in {1906, 1907, 1908}:
            mints[year] = ("P", "D", "O", "S")
        elif year == 1909:
            mints[year] = ("P", "O", "S")
        elif year == 1910:
            mints[year] = ("P", "S")
        elif year in {1911, 1912, 1913, 1915}:
            mints[year] = ("P", "D", "S")
        elif year == 1914:
            mints[year] = ("P", "S")
    return _coin_range(
        "Barber Half Dollar",
        "half_dollar",
        mints,
        ["barber"],
        keys={(1892, "O"), (1892, "S"), (1897, "O"), (1904, "S"), (1914, "P")},
    )


def _walking_liberty_slots(start_year: int = 1916) -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1916: ("P", "D", "S"), 1917: ("P", "D", "S"), 1918: ("P", "D", "S"),
        1919: ("P", "D", "S"), 1920: ("P", "D", "S"), 1921: ("P", "D", "S"),
        1923: ("S",), 1927: ("S",), 1928: ("S",), 1929: ("D", "S"),
        1933: ("S",), 1934: ("P", "D", "S"), 1935: ("P", "D", "S"),
        1936: ("P", "D", "S"), 1937: ("P", "D", "S"), 1938: ("P", "D"),
        1939: ("P", "D", "S"), 1940: ("P", "S"), 1941: ("P", "D", "S"),
        1942: ("P", "D", "S"), 1943: ("P", "D", "S"), 1944: ("P", "D", "S"),
        1945: ("P", "D", "S"), 1946: ("P", "D", "S"), 1947: ("P", "D"),
    }
    filtered = {y: m for y, m in mints.items() if y >= start_year}
    return _coin_range(
        "Walking Liberty Half Dollar",
        "half_dollar",
        filtered,
        ["walking liberty"],
        keys={(1916, "S"), (1921, "P"), (1921, "D"), (1921, "S"), (1938, "D")},
    )


def _franklin_half_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1948: ("P", "D"), 1949: ("P", "D", "S"), 1950: ("P", "D"),
        1951: ("P", "D", "S"), 1952: ("P", "D", "S"), 1953: ("P", "D", "S"),
        1954: ("P", "D", "S"), 1955: ("P",), 1956: ("P",), 1957: ("P", "D"),
        1958: ("P", "D"), 1959: ("P", "D"), 1960: ("P", "D"),
        1961: ("P", "D"), 1962: ("P", "D"), 1963: ("P", "D"),
    }
    return _coin_range(
        "Franklin Half Dollar",
        "half_dollar",
        mints,
        ["franklin"],
        semi_keys={(1948, "P"), (1949, "S"), (1953, "P"), (1955, "P")},
    )


def _kennedy_silver_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1964: ("P", "D"), 1965: ("P",), 1966: ("P",), 1967: ("P",),
        1968: ("D", "S"), 1969: ("D", "S"), 1970: ("D", "S"),
    }
    return _coin_range(
        "Kennedy Half Dollar (Silver)",
        "half_dollar",
        mints,
        ["kennedy"],
        keys={(1970, "D")},
    )


def _kennedy_complete_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {}
    for year in range(1964, 2027):
        if year == 1964:
            mints[year] = ("P", "D")
        elif year <= 1967:
            mints[year] = ("P",)
        elif year <= 1970:
            mints[year] = ("D",)
        elif year == 1975:
            continue
        else:
            mints[year] = ("P", "D")
    return _coin_range("Kennedy Half Dollar", "half_dollar", mints, ["kennedy"], keys={(1970, "D"), (1987, "P"), (1987, "D")})


_CLASSIC_COMMEM_HALVES: list[tuple[int, str, bool]] = [
    (1892, "Columbian Exposition", False), (1915, "Panama-Pacific", True), (1918, "Illinois Centennial", False),
    (1920, "Maine Centennial", False), (1920, "Pilgrim Tercentenary", False), (1921, "Missouri Centennial", True),
    (1921, "Alabama Centennial", False), (1922, "Grant Memorial", False), (1923, "Monroe Doctrine", False),
    (1924, "Huguenot-Walloon", False), (1925, "Lexington-Concord", False), (1925, "Stone Mountain", False),
    (1925, "California Diamond Jubilee", False), (1925, "Fort Vancouver", True), (1926, "Sesquicentennial", False),
    (1926, "Oregon Trail", False), (1927, "Vermont Sesquicentennial", False), (1928, "Hawaiian Sesquicentennial", True),
    (1934, "Maryland Tercentenary", False), (1934, "Texas Centennial", False), (1934, "Daniel Boone", False),
    (1935, "Connecticut Tercentenary", True), (1935, "Arkansas Centennial", False), (1935, "Hudson Sesquicentennial", True),
    (1935, "California-Pacific (San Diego)", False), (1935, "Old Spanish Trail", True), (1936, "Rhode Island", False),
    (1936, "Cleveland / Great Lakes", False), (1936, "Wisconsin Territorial", False), (1936, "Cincinnati Music Center", True),
    (1936, "Long Island Tercentenary", False), (1936, "York County Maine", False), (1936, "Bridgeport Centennial", False),
    (1936, "Lynchburg Sesquicentennial", False), (1936, "Elgin Centennial", False), (1936, "Albany Charter", False),
    (1936, "San Francisco-Oakland Bay Bridge", False), (1936, "Columbia SC", False), (1936, "Arkansas Robinson", False),
    (1936, "Delaware Tercentenary", False), (1936, "Battle of Gettysburg", False), (1936, "Norfolk Bicentennial", False),
    (1937, "Roanoke Island", False), (1937, "Battle of Antietam", False), (1938, "New Rochelle", False),
    (1946, "Iowa Centennial", False), (1946, "Booker T. Washington", False), (1951, "Washington-Carver", False),
    (1936, "Pan-Pacific / Grant Star", False), (1935, "Texas / Boone Variety", False),
]


def _classic_commem_slots() -> list[SlotSpec]:
    return [
        (
            f"{year} {name} Half Dollar",
            {"year": year, "denomination": "half_dollar", "keywords_any": [name.lower().split()[0], "commemorative"], "slot_tier": "KEY_DATE" if key else "COMMON"},
            KEY_WEIGHT if key else 1.0,
            key,
        )
        for year, name, key in _CLASSIC_COMMEM_HALVES
    ]


# ---------------------------------------------------------------------------
# U.S. Dollars
# ---------------------------------------------------------------------------
def _trade_dollar_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1873: ("P", "CC", "S"), 1874: ("P", "CC", "S"), 1875: ("P", "CC", "S"),
        1876: ("P", "CC", "S"), 1877: ("P", "CC", "S"), 1878: ("CC", "S"),
    }
    slots = _coin_range("Trade Dollar", "dollar", mints, ["trade dollar"], keys={(1878, "CC")})
    slots.append(("1873-P Trade Dollar (Proof/Variety)", {"year": 1873, "mint_mark": "P", "denomination": "dollar", "keywords_any": ["trade dollar"], "slot_tier": "COMMON"}, 1.0, False))
    return slots


def _morgan_cc_slots() -> list[SlotSpec]:
    years = (1878, 1879, 1880, 1881, 1882, 1883, 1884, 1885, 1889, 1890, 1891, 1892, 1893)
    return _coin_range(
        "Morgan Dollar",
        "dollar",
        {y: ("CC",) for y in years},
        ["morgan"],
        keys={(1879, "CC"), (1889, "CC"), (1893, "CC")},
    )


def _peace_dollar_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1921: ("P",), 1922: ("P", "D", "S"), 1923: ("P", "D", "S"),
        1924: ("P", "S"), 1925: ("P", "S"), 1926: ("P", "D", "S"),
        1927: ("P", "D", "S"), 1928: ("P", "S"), 1934: ("P", "D", "S"),
        1935: ("P", "S"),
    }
    return _coin_range("Peace Dollar", "dollar", mints, ["peace"], keys={(1921, "P"), (1928, "P"), (1934, "S")})


def _eisenhower_dollar_slots() -> list[SlotSpec]:
    mints: dict[int, tuple[str, ...]] = {
        1971: ("P", "D", "S"), 1972: ("P", "D", "S"), 1973: ("P", "D", "S"),
        1974: ("P", "D", "S"), 1977: ("P", "D"), 1978: ("P", "D"),
    }
    slots = _coin_range("Eisenhower Dollar", "dollar", mints, ["eisenhower", "ike"])
    slots.extend([
        ("1976 Eisenhower Dollar (Type 1)", {"year": 1976, "mint_mark": "P", "denomination": "dollar", "keywords_any": ["eisenhower", "ike", "type 1"], "slot_tier": "COMMON"}, 1.0, False),
        ("1976 Eisenhower Dollar (Type 2)", {"year": 1976, "mint_mark": "P", "denomination": "dollar", "keywords_any": ["eisenhower", "ike", "type 2"], "slot_tier": "COMMON"}, 1.0, False),
        ("1976-D Eisenhower Dollar (Type 1)", {"year": 1976, "mint_mark": "D", "denomination": "dollar", "keywords_any": ["eisenhower", "ike", "type 1"], "slot_tier": "COMMON"}, 1.0, False),
        ("1976-D Eisenhower Dollar (Type 2)", {"year": 1976, "mint_mark": "D", "denomination": "dollar", "keywords_any": ["eisenhower", "ike", "type 2"], "slot_tier": "COMMON"}, 1.0, False),
        ("1976-S Eisenhower Dollar (40% Silver)", {"year": 1976, "mint_mark": "S", "denomination": "dollar", "keywords_any": ["eisenhower", "ike", "silver"], "slot_tier": "SEMI_KEY"}, 1.25, True),
        ("1972 Eisenhower Dollar (Type 2)", {"year": 1972, "mint_mark": "P", "denomination": "dollar", "keywords_any": ["eisenhower", "ike", "type 2"], "slot_tier": "KEY_DATE"}, KEY_WEIGHT, True),
    ])
    return slots


def _sba_sac_slots() -> list[SlotSpec]:
    slots = _coin_range(
        "Susan B. Anthony Dollar",
        "dollar",
        {1979: ("P", "D", "S"), 1980: ("P", "D", "S"), 1981: ("P", "D", "S"), 1999: ("P", "D")},
        ["susan", "anthony", "sba"],
        keys={(1981, "P"), (1981, "D"), (1981, "S")},
    )
    for year in range(2000, 2027):
        slots.append((
            f"{year} Sacagawea / Native American Dollar",
            {"year": year, "denomination": "dollar", "keywords_any": ["sacagawea", "native american"], "slot_tier": "COMMON"},
            1.0,
            False,
        ))
    return slots


_PRESIDENTS: list[tuple[int, str]] = [
    (2007, "George Washington"), (2007, "John Adams"), (2007, "Thomas Jefferson"), (2007, "James Madison"),
    (2008, "James Monroe"), (2008, "John Quincy Adams"), (2008, "Andrew Jackson"), (2008, "Martin Van Buren"),
    (2009, "William Henry Harrison"), (2009, "John Tyler"), (2009, "James K. Polk"), (2009, "Zachary Taylor"),
    (2010, "Millard Fillmore"), (2010, "Franklin Pierce"), (2010, "James Buchanan"), (2010, "Abraham Lincoln"),
    (2011, "Andrew Johnson"), (2011, "Ulysses S. Grant"), (2011, "Rutherford B. Hayes"), (2011, "James A. Garfield"),
    (2012, "Chester A. Arthur"), (2012, "Grover Cleveland (1st)"), (2012, "Benjamin Harrison"), (2012, "Grover Cleveland (2nd)"),
    (2013, "William McKinley"), (2013, "Theodore Roosevelt"), (2013, "William Howard Taft"), (2013, "Woodrow Wilson"),
    (2014, "Warren G. Harding"), (2014, "Calvin Coolidge"), (2014, "Herbert Hoover"), (2014, "Franklin D. Roosevelt"),
    (2015, "Harry S. Truman"), (2015, "Dwight D. Eisenhower"), (2015, "John F. Kennedy"), (2015, "Lyndon B. Johnson"),
    (2016, "Richard M. Nixon"), (2016, "Gerald R. Ford"), (2016, "Ronald Reagan"), (2020, "George H.W. Bush"),
]


def _presidential_dollar_slots() -> list[SlotSpec]:
    return [
        (
            f"{year} {name} Presidential Dollar",
            {"year": year, "denomination": "dollar", "keywords_any": [name.split()[-1].lower().rstrip(")"), "presidential"], "slot_tier": "COMMON"},
            1.0,
            False,
        )
        for year, name in _PRESIDENTS
    ]


# ---------------------------------------------------------------------------
# Sovereign Bullion
# ---------------------------------------------------------------------------
_QUEENS_BEASTS: list[str] = [
    "Lion of England", "Griffin of Edward III", "Red Dragon of Wales", "Unicorn of Scotland",
    "Black Bull of Clarence", "Falcon of the Plantagenets", "Yale of Beaufort", "White Lion of Mortimer",
    "White Horse of Hanover", "White Greyhound of Richmond", "Completer Coin",
]

_LUNAR_ANIMALS: list[str] = [
    "Mouse", "Ox", "Tiger", "Rabbit", "Dragon", "Snake",
    "Horse", "Goat", "Monkey", "Rooster", "Dog", "Pig",
]


# ---------------------------------------------------------------------------
# Paper Currency & Goldbacks
# ---------------------------------------------------------------------------
_FRB_DISTRICTS: list[tuple[str, str, int]] = [
    ("A", "Boston", 1), ("B", "New York", 2), ("C", "Philadelphia", 3), ("D", "Cleveland", 4),
    ("E", "Richmond", 5), ("F", "Atlanta", 6), ("G", "Chicago", 7), ("H", "St. Louis", 8),
    ("I", "Minneapolis", 9), ("J", "Kansas City", 10), ("K", "Dallas", 11), ("L", "San Francisco", 12),
]

_SILVER_CERT_SLOTS: list[SlotSpec] = [
    _type_slot("$1 Silver Certificate (1928 Funnyback)", "$1", 1928, 1928, "silver certificate", "funnyback", key=True, category="PAPER"),
    _type_slot("$1 Silver Certificate (1934)", "$1", 1934, 1934, "silver certificate", category="PAPER"),
    _type_slot("$1 Silver Certificate (1935 Blue Seal)", "$1", 1935, 1935, "silver certificate", category="PAPER"),
    _type_slot("$1 Silver Certificate (1935A Hawaii Brown Seal)", "$1", 1935, 1935, "hawaii", "brown seal", key=True, category="PAPER"),
    _type_slot("$1 Silver Certificate (1935A North Africa Yellow Seal)", "$1", 1935, 1935, "north africa", "yellow seal", key=True, category="PAPER"),
    _type_slot("$1 Silver Certificate (1957 Blue Seal)", "$1", 1957, 1957, "silver certificate", category="PAPER"),
    _type_slot("$5 Silver Certificate (1934 Blue Seal)", "$5", 1934, 1934, "silver certificate", category="PAPER"),
    _type_slot("$5 Silver Certificate (1934A North Africa Yellow Seal)", "$5", 1934, 1934, "north africa", "yellow seal", key=True, category="PAPER"),
    _type_slot("$5 Silver Certificate (1953 Blue Seal)", "$5", 1953, 1953, "silver certificate", category="PAPER"),
    _type_slot("$10 Silver Certificate (1933/1934 Blue Seal)", "$10", 1933, 1934, "silver certificate", key=True, category="PAPER"),
    _type_slot("$10 Silver Certificate (1934A North Africa Yellow Seal)", "$10", 1934, 1934, "north africa", "yellow seal", key=True, category="PAPER"),
    _type_slot("$10 Silver Certificate (1953 Blue Seal)", "$10", 1953, 1953, "silver certificate", category="PAPER"),
]

_RED_SEAL_SLOTS: list[SlotSpec] = [
    _type_slot("$1 Legal Tender Red Seal (1928)", "$1", 1928, 1928, "legal tender", "red seal", key=True, category="PAPER"),
    _type_slot("$2 Legal Tender Red Seal (1928)", "$2", 1928, 1928, "legal tender", "red seal", category="PAPER"),
    _type_slot("$2 United States Note Red Seal (1953)", "$2", 1953, 1953, "united states note", "red seal", category="PAPER"),
    _type_slot("$2 United States Note Red Seal (1963)", "$2", 1963, 1963, "united states note", "red seal", category="PAPER"),
    _type_slot("$5 Legal Tender Red Seal (1928)", "$5", 1928, 1928, "legal tender", "red seal", category="PAPER"),
    _type_slot("$5 United States Note Red Seal (1953)", "$5", 1953, 1953, "united states note", "red seal", category="PAPER"),
    _type_slot("$5 United States Note Red Seal (1963)", "$5", 1963, 1963, "united states note", "red seal", category="PAPER"),
    _type_slot("$100 United States Note Red Seal (1966)", "$100", 1966, 1966, "united states note", "red seal", key=True, category="PAPER"),
]

_LARGE_SIZE_NOTES: list[SlotSpec] = [
    _type_slot("$1 Black Eagle Silver Certificate (1899)", "$1", 1899, 1899, "black eagle", category="PAPER"),
    _type_slot("$1 Educational Silver Certificate (1896)", "$1", 1896, 1896, "educational", key=True, category="PAPER"),
    _type_slot("$1 Sawhorse Legal Tender (1917)", "$1", 1917, 1917, "sawhorse", "legal tender", category="PAPER"),
    _type_slot("$2 Battleship Federal Reserve Bank Note (1918)", "$2", 1918, 1918, "battleship", key=True, category="PAPER"),
    _type_slot("$2 Educational Silver Certificate (1896)", "$2", 1896, 1896, "educational", key=True, category="PAPER"),
    _type_slot("$5 Indian Chief Silver Certificate (1899)", "$5", 1899, 1899, "chief", "indian", key=True, category="PAPER"),
    _type_slot("$5 Woodchopper Legal Tender (1907)", "$5", 1907, 1907, "woodchopper", category="PAPER"),
    _type_slot("$5 Educational Silver Certificate (1896)", "$5", 1896, 1896, "educational", key=True, category="PAPER"),
    _type_slot("$10 Bison Legal Tender (1901)", "$10", 1901, 1901, "bison", "buffalo", key=True, category="PAPER"),
    _type_slot("$10 Gold Certificate (1907/1922)", "$10", 1907, 1922, "gold certificate", category="PAPER"),
    _type_slot("$20 Gold Certificate (1906/1922)", "$20", 1906, 1922, "gold certificate", category="PAPER"),
    _type_slot("$100 Gold Certificate (1882/1922)", "$100", 1882, 1922, "gold certificate", key=True, category="PAPER"),
]


def _goldback_state_slots() -> list[SlotSpec]:
    state_denoms: list[tuple[str, tuple[str, ...]]] = [
        ("Utah", ("1", "5", "10", "25", "50")),
        ("Nevada", ("1", "5", "10", "25", "50")),
        ("New Hampshire", ("1", "5", "10", "25", "50")),
        ("Wyoming", ("1", "5", "10", "25", "50")),
        ("South Dakota", ("1", "5", "10", "25", "50")),
        ("Florida", ("1/2", "1", "2", "5", "10", "25", "50", "100")),
        ("Oklahoma", ("1/2", "1", "2", "5", "10", "25", "50", "100")),
    ]
    slots: list[SlotSpec] = []
    for state, denoms in state_denoms:
        for d in denoms:
            is_key = d in {"50", "100"}
            slots.append((
                f"{state} {d} Goldback",
                {
                    "category": "PAPER",
                    "denomination": f"{d}_goldback",
                    "keywords_any": ["goldback", state.lower()],
                    "slot_tier": "SEMI_KEY" if is_key else "COMMON",
                },
                1.25 if is_key else 1.0,
                is_key,
            ))
    return slots


# ---------------------------------------------------------------------------
# World Coins
# ---------------------------------------------------------------------------
_WORLD_LMU_GOLD: list[SlotSpec] = [
    ("French 20 Francs Rooster", {"denomination": "franc", "keywords_any": ["rooster", "20 francs"], "slot_tier": "COMMON"}, 1.0, False),
    ("French 20 Francs Napoleon III", {"keywords_any": ["napoleon", "20 francs"], "slot_tier": "COMMON"}, 1.0, False),
    ("Swiss 20 Francs Helvetia (Vreneli)", {"keywords_any": ["helvetia", "vreneli", "20 francs"], "slot_tier": "COMMON"}, 1.0, False),
    ("Italian 20 Lire Umberto / Vittorio", {"keywords_any": ["20 lire"], "slot_tier": "COMMON"}, 1.0, False),
    ("Belgian 20 Francs Leopold II", {"keywords_any": ["leopold", "20 francs"], "slot_tier": "COMMON"}, 1.0, False),
    ("British Gold Sovereign (Elizabeth II)", {"keywords_any": ["sovereign", "elizabeth"], "slot_tier": "COMMON"}, 1.0, False),
    ("British Gold Sovereign (Victoria / George V)", {"keywords_any": ["sovereign", "victoria", "george"], "slot_tier": "COMMON"}, 1.0, False),
    ("Mexican 50 Pesos Centenario", {"keywords_any": ["50 pesos", "centenario"], "slot_tier": "KEY_DATE"}, KEY_WEIGHT, True),
    ("Austrian 1 Ducat Gold (1915 Restrike)", {"keywords_any": ["ducat", "austrian"], "slot_tier": "COMMON"}, 1.0, False),
    ("Austrian 100 Corona Gold", {"keywords_any": ["corona", "austrian"], "slot_tier": "COMMON"}, 1.0, False),
]

_CANADIAN_1967: list[SlotSpec] = [
    ("1967 Canada 1¢ Dove", {"year": 1967, "denomination": "cent", "keywords_any": ["canada", "dove"], "slot_tier": "COMMON"}, 1.0, False),
    ("1967 Canada 5¢ Rabbit", {"year": 1967, "denomination": "nickel", "keywords_any": ["canada", "rabbit"], "slot_tier": "COMMON"}, 1.0, False),
    ("1967 Canada 10¢ Mackerel", {"year": 1967, "denomination": "dime", "keywords_any": ["canada", "mackerel"], "slot_tier": "COMMON"}, 1.0, False),
    ("1967 Canada 25¢ Bobcat / Lynx", {"year": 1967, "denomination": "quarter", "keywords_any": ["canada", "lynx", "bobcat"], "slot_tier": "COMMON"}, 1.0, False),
    ("1967 Canada 50¢ Wolf", {"year": 1967, "denomination": "half_dollar", "keywords_any": ["canada", "wolf"], "slot_tier": "COMMON"}, 1.0, False),
    ("1967 Canada $1 Goose", {"year": 1967, "denomination": "dollar", "keywords_any": ["canada", "goose"], "slot_tier": "SEMI_KEY"}, 1.25, True),
]


# ---------------------------------------------------------------------------
# Trading Cards
# ---------------------------------------------------------------------------
_POKEMON_JUNGLE_HOLOS = [
    "Clefable", "Electrode", "Flareon", "Jolteon", "Kangaskhan", "Mr. Mime",
    "Nidoqueen", "Pidgeot", "Pinsir", "Scyther", "Snorlax", "Vaporeon",
    "Venomoth", "Victreebel", "Vileplume", "Wigglytuff",
]

_MTG_POWER_NINE = [
    ("Black Lotus", 2.0), ("Ancestral Recall", KEY_WEIGHT), ("Time Walk", KEY_WEIGHT),
    ("Mox Sapphire", KEY_WEIGHT), ("Mox Jet", KEY_WEIGHT), ("Mox Pearl", KEY_WEIGHT),
    ("Mox Ruby", KEY_WEIGHT), ("Mox Emerald", KEY_WEIGHT), ("Timetwister", KEY_WEIGHT),
]

_BASEBALL_HOF_ROOKIES = [
    ("1948 Leaf #79 Jackie Robinson", "robinson", True),
    ("1951 Bowman #253 Mickey Mantle", "mantle", True),
    ("1951 Bowman #305 Willie Mays", "mays", True),
    ("1952 Topps #311 Mickey Mantle", "mantle", True),
    ("1954 Topps #128 Hank Aaron", "aaron", True),
    ("1955 Topps #123 Sandy Koufax", "koufax", False),
    ("1955 Topps #164 Roberto Clemente", "clemente", True),
    ("1958 Topps #47 Roger Maris", "maris", False),
    ("1959 Topps #514 Bob Gibson", "gibson", False),
    ("1963 Topps #537 Pete Rose", "rose", False),
    ("1968 Topps #177 Nolan Ryan", "ryan", True),
    ("1969 Topps #260 Reggie Jackson", "jackson", False),
    ("1973 Topps #615 Mike Schmidt", "schmidt", False),
    ("1975 Topps #223 Robin Yount", "yount", False),
    ("1975 Topps #228 George Brett", "brett", False),
    ("1979 Topps #116 Ozzie Smith", "ozzie smith", False),
    ("1980 Topps #482 Rickey Henderson", "henderson", False),
    ("1982 Topps Traded #98T Cal Ripken Jr.", "ripken", False),
    ("1983 Topps #83 Ryne Sandberg", "sandberg", False),
    ("1983 Topps #482 Tony Gwynn", "gwynn", False),
    ("1984 Fleer Update #U-93 Kirby Puckett", "puckett", False),
    ("1989 Upper Deck #1 Ken Griffey Jr.", "griffey", True),
    ("1990 Leaf #300 Frank Thomas", "frank thomas", False),
    ("1992 Bowman #302 Mariano Rivera", "rivera", False),
    ("1993 SP #279 Derek Jeter", "jeter", True),
]


EXPANDED_TEMPLATES: list[TemplateSpec] = [
    # U.S. Type Sets
    {
        "slug": "dansco-7070-gold-page",
        "name": "Dansco 7070 Gold Type Page (1849–1933)",
        "category": "COIN",
        "subcategory": "US_TYPE",
        "description": "Pre-1933 U.S. Gold type page complementing the Dansco 7070: $1 through $20 Double Eagles.",
        "slots": _DANSCO_7070_GOLD,
    },
    {
        "slug": "constitutional-90-silver-type-set",
        "name": "Constitutional Silver Type Starter Set",
        "category": "COIN",
        "subcategory": "US_TYPE",
        "description": "One representative coin of each classic U.S. 90%, 40%, and 35% silver circulating type.",
        "slots": _CONSTITUTIONAL_90_SILVER,
    },
    # U.S. Cents & Early Copper
    {
        "slug": "early-us-copper-minor-type-set",
        "name": "Early U.S. Copper & Minor Type Set",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Half Cents, Large Cents, Two-Cent, Three-Cent Silver & Nickel, and Twenty-Cent types.",
        "slots": _EARLY_COPPER_MINOR,
    },
    {
        "slug": "indian-head-cents",
        "name": "Flying Eagle & Indian Head Cents (1856–1909)",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Complete Flying Eagle and Indian Head cent date and mint-mark set (1856–1909).",
        "slots": _indian_head_cent_slots(),
    },
    {
        "slug": "lincoln-memorial-cents",
        "name": "Lincoln Memorial & Bicentennial Cents (1959–2009)",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Lincoln Memorial cents plus all 4 reverses of the 2009 Bicentennial program.",
        "slots": _lincoln_memorial_slots(),
    },
    {
        "slug": "lincoln-shield-cents",
        "name": "Lincoln Union Shield Cents (2010–2026)",
        "category": "COIN",
        "subcategory": "US_CENTS",
        "description": "Modern Union Shield Lincoln cents (P & D) including the 2019-W collector issue.",
        "slots": _lincoln_shield_slots(),
    },
    # U.S. Nickels
    {
        "slug": "shield-nickels",
        "name": "Shield Nickels (1866–1883)",
        "category": "COIN",
        "subcategory": "US_NICKELS",
        "description": "Complete Shield Nickel date set including 1867 With Rays and No Rays.",
        "slots": _shield_nickel_slots(),
    },
    {
        "slug": "liberty-v-nickels",
        "name": "Liberty Head (V) Nickels (1883–1912)",
        "category": "COIN",
        "subcategory": "US_NICKELS",
        "description": "Complete Liberty Head V Nickel set including 1883 No Cents, 1885, 1886, and 1912-S.",
        "slots": _liberty_v_nickel_slots(),
    },
    {
        "slug": "buffalo-nickels",
        "name": "Buffalo Nickels (1913–1938)",
        "category": "COIN",
        "subcategory": "US_NICKELS",
        "description": "Complete Buffalo Nickel date and mint-mark set including 1913 Type 1 and Type 2.",
        "slots": _buffalo_nickel_slots(),
    },
    {
        "slug": "jefferson-war-nickels",
        "name": "Jefferson Wartime Silver Nickels (1942–1945)",
        "category": "COIN",
        "subcategory": "US_NICKELS",
        "description": "Complete 11-coin 35% silver wartime Jefferson Nickel short set.",
        "slots": _jefferson_war_nickels(),
    },
    {
        "slug": "jefferson-nickels",
        "name": "Jefferson Nickels Classic (1938–1964)",
        "category": "COIN",
        "subcategory": "US_NICKELS",
        "description": "Classic Jefferson Nickel date and mint-mark set, 1938–1964.",
        "slots": _jefferson_classic_slots(),
    },
    {
        "slug": "jefferson-nickels-modern",
        "name": "Jefferson Nickels Modern (1965–2026)",
        "category": "COIN",
        "subcategory": "US_NICKELS",
        "description": "Modern Jefferson Nickels from 1965 through 2026.",
        "slots": _jefferson_modern_slots(),
    },
    # U.S. Dimes
    {
        "slug": "barber-dimes",
        "name": "Barber Dimes (1892–1916)",
        "category": "COIN",
        "subcategory": "US_DIMES",
        "description": "Complete Barber Dime date and mint-mark set, 1892–1916.",
        "slots": _barber_dime_slots(),
    },
    {
        "slug": "mercury-dimes",
        "name": "Mercury Dimes (1916–1945)",
        "category": "COIN",
        "subcategory": "US_DIMES",
        "description": "Complete Winged Liberty Head (Mercury) Dime set, 1916–1945.",
        "slots": _mercury_dime_slots(),
    },
    {
        "slug": "roosevelt-dimes-silver",
        "name": "Roosevelt Dimes 90% Silver (1946–1964)",
        "category": "COIN",
        "subcategory": "US_DIMES",
        "description": "Complete 48-coin 90% silver Roosevelt Dime run, 1946–1964.",
        "slots": _roosevelt_silver_slots(),
    },
    {
        "slug": "roosevelt-dimes-clad",
        "name": "Roosevelt Dimes Clad (1965–2026)",
        "category": "COIN",
        "subcategory": "US_DIMES",
        "description": "Modern clad Roosevelt Dimes including the 1996-W key issue.",
        "slots": _roosevelt_clad_slots(),
    },
    # U.S. Quarters
    {
        "slug": "barber-quarters",
        "name": "Barber Quarters (1892–1916)",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "Complete Barber Quarter set including 1896-S, 1901-S, and 1913-S keys.",
        "slots": _barber_quarter_slots(),
    },
    {
        "slug": "standing-liberty-quarters",
        "name": "Standing Liberty Quarters (1916–1930)",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "Complete Standing Liberty Quarter set including 1917 Type 1 and Type 2.",
        "slots": _slq_slots(),
    },
    {
        "slug": "washington-quarters-silver",
        "name": "Washington Quarters 90% Silver (1932–1964)",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "Complete 90% silver Washington Quarter set including 1932-D and 1932-S.",
        "slots": _washington_silver_slots(),
    },
    {
        "slug": "washington-quarters-clad",
        "name": "Washington Quarters Clad (1965–1998)",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "Classic clad Washington Quarters from 1965 through 1998.",
        "slots": _washington_clad_slots(),
    },
    {
        "slug": "state-and-territories-quarters",
        "name": "50 State & Territories Quarters (1999–2009)",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "All 50 State designs plus 6 D.C. & U.S. Territories quarters.",
        "slots": _state_quarters_slots(),
    },
    {
        "slug": "atb-national-parks-quarters",
        "name": "America the Beautiful Quarters (2010–2021)",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "All 56 National Park designs plus the 10 scarce 2019-W and 2020-W issues.",
        "slots": _atb_quarters_slots(),
    },
    {
        "slug": "american-women-quarters",
        "name": "American Women & 2026 Semiquincentennial Quarters",
        "category": "COIN",
        "subcategory": "US_QUARTERS",
        "description": "All 20 American Women Quarters (2022–2025) plus 5 2026 Semiquincentennial designs.",
        "slots": _awq_slots(),
    },
    # U.S. Half Dollars
    {
        "slug": "barber-half-dollars",
        "name": "Barber Half Dollars (1892–1915)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "Complete Barber Half Dollar date and mint-mark set, 1892–1915.",
        "slots": _barber_half_slots(),
    },
    {
        "slug": "walking-liberty-halves",
        "name": "Walking Liberty Half Dollars (1916–1947)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "Complete Walking Liberty Half Dollar set, 1916–1947.",
        "slots": _walking_liberty_slots(1916),
    },
    {
        "slug": "walking-liberty-halves-short",
        "name": "Walking Liberty Short Set (1941–1947)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "Popular 20-coin Walking Liberty Half Dollar starter short set.",
        "slots": _walking_liberty_slots(1941),
    },
    {
        "slug": "franklin-half-dollars",
        "name": "Franklin Half Dollars (1948–1963)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "Complete 35-coin 90% silver Franklin Half Dollar set, 1948–1963.",
        "slots": _franklin_half_slots(),
    },
    {
        "slug": "kennedy-halves-silver",
        "name": "Kennedy Half Dollars Silver Era (1964–1970)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "All 90% (1964) and 40% (1965–1970) silver Kennedy Half Dollars incl. 1970-D.",
        "slots": _kennedy_silver_slots(),
    },
    {
        "slug": "kennedy-halves-complete",
        "name": "Kennedy Half Dollars Complete (1964–2026)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "Kennedy Half Dollars from 1964 silver through modern clad & NIFC issues.",
        "slots": _kennedy_complete_slots(),
    },
    {
        "slug": "classic-commemorative-halves",
        "name": "Classic Commemorative Half Dollars (50-Coin Type)",
        "category": "COIN",
        "subcategory": "US_HALVES",
        "description": "Classic 50-coin U.S. commemorative silver half dollar type set (1892–1954).",
        "slots": _classic_commem_slots(),
    },
    # U.S. Dollars
    {
        "slug": "trade-dollars",
        "name": "U.S. Trade Dollars (1873–1878)",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "U.S. Trade Dollar circulation date and mint-mark set including 1878-CC.",
        "slots": _trade_dollar_slots(),
    },
    {
        "slug": "morgan-dollars-cc",
        "name": "Morgan Dollars — Carson City (CC) Set",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "All 13 iconic Carson City (CC) Morgan Silver Dollars, 1878–1893.",
        "slots": _morgan_cc_slots(),
    },
    {
        "slug": "peace-dollars",
        "name": "Peace Silver Dollars (1921–1935)",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "Complete 24-coin Peace Silver Dollar set including 1921 High Relief & 1928.",
        "slots": _peace_dollar_slots(),
    },
    {
        "slug": "eisenhower-dollars",
        "name": "Eisenhower Dollars (1971–1978)",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "Clad and 40% silver Eisenhower Dollars including 1972 Type 2 & 1976 Type 1/2.",
        "slots": _eisenhower_dollar_slots(),
    },
    {
        "slug": "sba-and-sacagawea-dollars",
        "name": "SBA & Sacagawea / Native American Dollars",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "Susan B. Anthony (1979–1999) and Sacagawea / Native American Dollars (2000–2026).",
        "slots": _sba_sac_slots(),
    },
    {
        "slug": "presidential-dollars",
        "name": "Presidential Dollar Coins (2007–2020)",
        "category": "COIN",
        "subcategory": "US_DOLLARS",
        "description": "All 40 Presidential $1 coins from George Washington to George H.W. Bush.",
        "slots": _presidential_dollar_slots(),
    },
    # Sovereign Bullion
    {
        "slug": "american-gold-eagles",
        "name": "American Gold Eagles (1986–2026)",
        "category": "COIN",
        "subcategory": "BULLION",
        "description": "Annual American Gold Eagle bullion date run including 2021 Type 1 & Type 2.",
        "slots": _annual_bullion(
            "American Gold Eagle",
            1986,
            2026,
            ["gold eagle", "american eagle"],
            keys={1991},
            split_2021=True,
        ),
    },
    {
        "slug": "canadian-silver-maple-leafs",
        "name": "Canadian Silver Maple Leafs (1988–2026)",
        "category": "COIN",
        "subcategory": "BULLION",
        "description": "Royal Canadian Mint 1 oz .9999 Silver Maple Leaf annual date run.",
        "slots": _annual_bullion(
            "Silver Maple Leaf",
            1988,
            2026,
            ["maple leaf", "canada", "maple"],
            keys={1996, 1997},
        ),
    },
    {
        "slug": "mexican-silver-libertads",
        "name": "Mexican Silver Libertads (1982–2026)",
        "category": "COIN",
        "subcategory": "BULLION",
        "description": "Casa de Moneda 1 oz Silver Libertad annual date run including 1998 key.",
        "slots": _annual_bullion(
            "Silver Libertad",
            1982,
            2026,
            ["libertad", "mexico"],
            keys={1996, 1997, 1998, 1999},
        ),
    },
    {
        "slug": "royal-mint-queens-beasts",
        "name": "Royal Mint Queen's Beasts (11-Coin Set)",
        "category": "COIN",
        "subcategory": "BULLION",
        "description": "All 10 heraldic Queen's Beasts plus the Completer Coin.",
        "slots": [
            (
                f"Queen's Beasts — {beast}",
                {"keywords_any": ["queen's beast", "queens beast", beast.lower().split()[0]], "slot_tier": "KEY_DATE" if beast == "Completer Coin" else "COMMON"},
                KEY_WEIGHT if beast == "Completer Coin" else 1.0,
                beast == "Completer Coin",
            )
            for beast in _QUEENS_BEASTS
        ],
    },
    {
        "slug": "perth-mint-lunar-zodiac",
        "name": "Perth Mint Lunar Zodiac (12-Coin Set)",
        "category": "COIN",
        "subcategory": "BULLION",
        "description": "Complete 12-animal Chinese Zodiac set from the Perth Mint Lunar series.",
        "slots": [
            (
                f"Lunar Year of the {animal}",
                {"keywords_any": ["lunar", animal.lower()], "slot_tier": "KEY_DATE" if animal == "Dragon" else "COMMON"},
                KEY_WEIGHT if animal == "Dragon" else 1.0,
                animal == "Dragon",
            )
            for animal in _LUNAR_ANIMALS
        ],
    },
    # Paper Currency & Goldbacks
    {
        "slug": "us-frn-12-districts",
        "name": "Federal Reserve 12-District Set",
        "category": "PAPER",
        "subcategory": "CURRENCY",
        "description": "One Federal Reserve Note from each of the 12 districts (A1 Boston – L12 San Francisco).",
        "slots": [
            (
                f"{letter}{num} — {city} Federal Reserve",
                {"category": "PAPER", "keywords_any": [city.lower(), f"district {num}", f"{letter}{num}".lower()], "slot_tier": "SEMI_KEY" if letter in {"I", "J", "H"} else "COMMON"},
                1.25 if letter in {"I", "J", "H"} else 1.0,
                letter in {"I", "J", "H"},
            )
            for letter, city, num in _FRB_DISTRICTS
        ],
    },
    {
        "slug": "us-silver-certificates",
        "name": "U.S. Silver Certificates & WWII Emergency Notes",
        "category": "PAPER",
        "subcategory": "CURRENCY",
        "description": "Small-size Blue Seal Silver Certificates plus WWII Hawaii and North Africa notes.",
        "slots": _SILVER_CERT_SLOTS,
    },
    {
        "slug": "us-red-seal-legal-tender",
        "name": "U.S. Legal Tender Red Seal Type Set",
        "category": "PAPER",
        "subcategory": "CURRENCY",
        "description": "Small-size $1, $2, $5, and $100 Red Seal United States Notes (1928–1966).",
        "slots": _RED_SEAL_SLOTS,
    },
    {
        "slug": "us-large-size-type-notes",
        "name": "U.S. Large-Size (Horseblanket) Type Notes",
        "category": "PAPER",
        "subcategory": "CURRENCY",
        "description": "Iconic large-size U.S. currency types: Black Eagle, Educational, Chief, Bison & Gold Certs.",
        "slots": _LARGE_SIZE_NOTES,
    },
    {
        "slug": "goldbacks-complete-states",
        "name": "Goldbacks Complete State & Denomination Set",
        "category": "PAPER",
        "subcategory": "CURRENCY",
        "description": "Goldback notes across Utah, Nevada, New Hampshire, Wyoming, South Dakota, Florida, and Oklahoma.",
        "slots": _goldback_state_slots(),
    },
    # World Coins
    {
        "slug": "world-lmu-sovereign-gold",
        "name": "World LMU & Sovereign Gold Type Set",
        "category": "COIN",
        "subcategory": "WORLD",
        "description": "Classic European & Mexican sovereign gold: 20 Francs, Sovereigns, 50 Pesos, Ducats.",
        "slots": _WORLD_LMU_GOLD,
    },
    {
        "slug": "canadian-1967-centennial",
        "name": "Canadian 1967 Centennial Wildlife Set",
        "category": "COIN",
        "subcategory": "WORLD",
        "description": "Complete 6-coin Alex Colville wildlife circulating set from 1967.",
        "slots": _CANADIAN_1967,
    },
    # Trading Cards
    {
        "slug": "pokemon-jungle-holos",
        "name": "Pokémon Jungle Holo Set (16 Cards)",
        "category": "CARD",
        "subcategory": "CARDS",
        "description": "All 16 holographic rare cards from the 1999 Pokémon Jungle expansion.",
        "slots": [
            (
                f"#{idx} {name} (Holo)",
                {"category": "CARD", "card_set": "Jungle", "card_number": str(idx), "keywords_any": [name.lower()], "slot_tier": "KEY_DATE" if name in {"Snorlax", "Jolteon", "Flareon", "Vaporeon"} else "COMMON"},
                KEY_WEIGHT if name in {"Snorlax", "Jolteon", "Flareon", "Vaporeon"} else 1.0,
                name in {"Snorlax", "Jolteon", "Flareon", "Vaporeon"},
            )
            for idx, name in enumerate(_POKEMON_JUNGLE_HOLOS, start=1)
        ],
    },
    {
        "slug": "mtg-power-nine",
        "name": "Magic: The Gathering — Power Nine",
        "category": "CARD",
        "subcategory": "CARDS",
        "description": "The 9 iconic restricted vintage Magic: The Gathering cards.",
        "slots": [
            (
                name,
                {"category": "CARD", "keywords_any": [name.lower()], "slot_tier": "KEY_DATE"},
                weight,
                True,
            )
            for name, weight in _MTG_POWER_NINE
        ],
    },
    {
        "slug": "baseball-hof-rookies",
        "name": "Baseball Hall of Fame Rookie Cards (25 Keys)",
        "category": "CARD",
        "subcategory": "CARDS",
        "description": "25 iconic post-war Hall of Fame rookie cards modeled on registry key sets.",
        "slots": [
            (
                label,
                {"category": "CARD", "keywords_any": [kw], "slot_tier": "KEY_DATE" if is_key else "COMMON"},
                KEY_WEIGHT if is_key else 1.0,
                is_key,
            )
            for label, kw, is_key in _BASEBALL_HOF_ROOKIES
        ],
    },
]
