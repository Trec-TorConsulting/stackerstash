"""Hierarchical collectible taxonomy: seed, path helpers, grow-on-ID, backfill."""

from __future__ import annotations

import re
from dataclasses import dataclass

from django.db import transaction
from django.utils.text import slugify

from apps.catalog.models import CollectionItem, TaxonomyNode

# Display path segments use human names; stored TaxonomyNode.path uses "/".
MAIN_COINS = "Coins"
MAIN_PAPER = "Paper Currency"
# Path segments must not contain "/" (path delimiter).
MAIN_BARS = "Bars & Ingots"
MAIN_ROUNDS = "Rounds"
MAIN_CARDS = "Trading Cards"
MAIN_OTHER = "Other"

SORT_TO_MAIN = {
    CollectionItem.SortCategory.COIN: MAIN_COINS,
    CollectionItem.SortCategory.PAPER: MAIN_PAPER,
    CollectionItem.SortCategory.BAR: MAIN_BARS,
    CollectionItem.SortCategory.ROUND: MAIN_ROUNDS,
    CollectionItem.SortCategory.CARD: MAIN_CARDS,
    CollectionItem.SortCategory.OTHER: MAIN_OTHER,
}

MAIN_TO_SORT = {v: k for k, v in SORT_TO_MAIN.items()}

# Seed tree: nested dict of display name -> children (dict or None for leafish branch)
SEED_TREE: dict[str, dict | None] = {
    MAIN_COINS: {
        "Flip-2x2": None,
        "World": {
            "United States": None,
            "Canada": None,
            "Mexico": None,
            "United Kingdom": None,
            "Ancient": None,
        },
        "United States": None,
    },
    MAIN_PAPER: {
        "Goldback": None,
        "Silverback": None,
        "World": {
            "United States": None,
            "Canada": None,
            "Mexico": None,
            "United Kingdom": None,
        },
    },
    MAIN_BARS: {
        "Geiger Edelmetalle": None,
        "Valcambi": None,
        "PAMP Suisse": None,
        "Royal Canadian Mint": None,
        "Other Mint": None,
    },
    MAIN_ROUNDS: {
        "Geiger Edelmetalle": None,
        "Valcambi": None,
        "Other Mint": None,
    },
    MAIN_CARDS: {
        "Frack": None,
        "Trading": {
            "Baseball": None,
            "Football": None,
            "Basketball": None,
            "Hockey": None,
            "Pokemon": None,
            "Magic: The Gathering": None,
            "Other": None,
        },
    },
    MAIN_OTHER: None,
}


def path_join(*parts: str) -> str:
    return "/".join(p.strip("/") for p in parts if p and str(p).strip())


def slug_for(name: str) -> str:
    s = slugify(name) or re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return (s or "node")[:80]


@transaction.atomic
def ensure_node(
    *,
    name: str,
    parent: TaxonomyNode | None = None,
    kind: str = TaxonomyNode.Kind.BRANCH,
) -> TaxonomyNode:
    slug = slug_for(name)
    parent_path = parent.path if parent else ""
    path = path_join(parent_path, name) if parent else name
    existing = TaxonomyNode.objects.filter(path=path).first()
    if existing:
        return existing
    node, _ = TaxonomyNode.objects.get_or_create(
        parent=parent,
        slug=slug,
        defaults={"name": name, "kind": kind, "path": path, "sort_key": slug},
    )
    if node.path != path:
        node.path = path
        node.name = name
        node.save(update_fields=["path", "name", "updated_at"])
    return node


def _seed_branch(parent: TaxonomyNode | None, tree: dict[str, dict | None] | None, *, main: bool) -> int:
    count = 0
    if tree is None:
        return count
    for name, children in tree.items():
        kind = TaxonomyNode.Kind.MAIN if main and parent is None else TaxonomyNode.Kind.BRANCH
        if children is None:
            kind = TaxonomyNode.Kind.BRANCH
        node = ensure_node(name=name, parent=parent, kind=kind if parent else TaxonomyNode.Kind.MAIN)
        count += 1
        if isinstance(children, dict):
            count += _seed_branch(node, children, main=False)
    return count


@transaction.atomic
def seed_taxonomy(*, force: bool = False) -> int:
    """Idempotently seed the canonical taxonomy tree. Returns nodes touched/created count."""
    if not force and TaxonomyNode.objects.filter(kind=TaxonomyNode.Kind.MAIN).count() >= 5:
        # Still ensure missing branches
        pass
    return _seed_branch(None, SEED_TREE, main=True)


def get_node_by_path(path: str) -> TaxonomyNode | None:
    return TaxonomyNode.objects.filter(path=path).first()


def ensure_path(segments: list[str], *, grounded: bool = True) -> TaxonomyNode | None:
    """Create or fetch a chain of nodes. If grounded is False, do not create missing nodes."""
    if not segments:
        return None
    parent: TaxonomyNode | None = None
    node: TaxonomyNode | None = None
    for i, raw in enumerate(segments):
        name = str(raw).strip()
        if not name:
            continue
        path = path_join(*(segments[: i + 1]))
        node = get_node_by_path(path)
        if node is None:
            if not grounded:
                return parent
            kind = TaxonomyNode.Kind.MAIN if parent is None else TaxonomyNode.Kind.BRANCH
            node = ensure_node(name=name, parent=parent, kind=kind)
        parent = node
    return node


@dataclass
class PathAssignment:
    node: TaxonomyNode
    path: str
    sort_category: str
    sort_subcategory: str


def assignment_from_node(node: TaxonomyNode) -> PathAssignment:
    parts = [p for p in node.path.split("/") if p]
    main = parts[0] if parts else MAIN_OTHER
    sort_cat = MAIN_TO_SORT.get(main, CollectionItem.SortCategory.OTHER)
    # Dual-write legacy subcategory: prefer country/franchise under World/Trading,
    # else the first branch under Main (Goldback, Flip-2x2, mint name, …).
    if len(parts) >= 3 and parts[1] in ("World", "Trading"):
        sub = parts[2]
    elif len(parts) > 1:
        sub = parts[1]
    else:
        sub = ""
    return PathAssignment(
        node=node,
        path=node.path,
        sort_category=sort_cat,
        sort_subcategory=sub[:120],
    )


def apply_assignment(item: CollectionItem, assignment: PathAssignment, *, override: bool = False) -> None:
    item.taxonomy_node = assignment.node
    item.taxonomy_path = assignment.path
    item.sort_category = assignment.sort_category
    item.sort_subcategory = assignment.sort_subcategory
    if override:
        item.sort_override = True


def backfill_item_from_sort(item: CollectionItem) -> PathAssignment | None:
    """Map legacy sort_category/subcategory into a taxonomy path."""
    main = SORT_TO_MAIN.get(item.sort_category or "", "")
    if not main:
        # Fall back from item.category
        cat_map = {
            CollectionItem.Category.COIN: MAIN_COINS,
            CollectionItem.Category.PAPER: MAIN_PAPER,
            CollectionItem.Category.BAR: MAIN_BARS,
            CollectionItem.Category.ROUND: MAIN_ROUNDS,
            CollectionItem.Category.CARD: MAIN_CARDS,
            CollectionItem.Category.FLIPPER: MAIN_COINS,
            CollectionItem.Category.SLAB: MAIN_COINS,
            CollectionItem.Category.OTHER: MAIN_OTHER,
        }
        main = cat_map.get(item.category, MAIN_OTHER)
    segments = [main]
    sub = (item.sort_subcategory or "").strip()
    title_l = (item.title or "").lower()
    attrs = item.attributes if isinstance(item.attributes, dict) else {}

    if main == MAIN_PAPER:
        if "goldback" in title_l or "goldback" in sub.lower():
            segments.append("Goldback")
        elif "silverback" in title_l or "silverback" in sub.lower():
            segments.append("Silverback")
        elif sub:
            segments.extend(["World", sub])
    elif main == MAIN_COINS:
        if item.category == CollectionItem.Category.FLIPPER or "flip" in sub.lower() or "2x2" in sub.lower():
            segments.append("Flip-2x2")
        elif sub.lower() in {"united states", "usa", "us"}:
            segments.append("United States")
        elif sub:
            segments.extend(["World", sub])
    elif main == MAIN_CARDS:
        if "frack" in title_l or "frack" in sub.lower():
            segments.append("Frack")
        elif sub:
            segments.extend(["Trading", sub])
        else:
            game = str(attrs.get("card_game") or "").strip()
            if game:
                segments.extend(["Trading", game])
    elif main in (MAIN_BARS, MAIN_ROUNDS):
        mint = (item.mint_or_refiner or sub or "").strip()
        if mint:
            # Prefer known premium names
            mint_l = mint.lower()
            if "geiger" in mint_l:
                segments.append("Geiger Edelmetalle")
            elif "valcambi" in mint_l:
                segments.append("Valcambi")
            elif "pamp" in mint_l:
                segments.append("PAMP Suisse")
            else:
                segments.append(mint)
        elif sub:
            segments.append(sub)
    elif sub:
        segments.append(sub)

    node = ensure_path(segments, grounded=True)
    if node is None:
        return None
    return assignment_from_node(node)


def grow_path_from_identify(
    segments: list[str],
    *,
    grounded: bool,
) -> TaxonomyNode | None:
    """Create missing path segments only when grounded evidence supports them."""
    return ensure_path(segments, grounded=grounded)


def serialize_tree() -> list[dict]:
    """Return nested tree for API."""

    def child_count(node: TaxonomyNode) -> int:
        return node.children.count()

    roots = TaxonomyNode.objects.filter(parent__isnull=True).order_by("sort_key", "name")

    def ser(node: TaxonomyNode) -> dict:
        kids = list(node.children.order_by("sort_key", "name"))
        return {
            "id": str(node.id),
            "name": node.name,
            "slug": node.slug,
            "kind": node.kind,
            "path": node.path,
            "child_count": child_count(node),
            "children": [ser(c) for c in kids],
        }

    return [ser(r) for r in roots]
