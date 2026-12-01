from __future__ import annotations

from urllib.parse import quote

import pytest
from django.core.management import call_command

from apps.catalog.models import CollectionItem, TaxonomyNode
from apps.catalog.taxonomy import (
    MAIN_BARS,
    MAIN_CARDS,
    MAIN_COINS,
    MAIN_PAPER,
    apply_assignment,
    backfill_item_from_sort,
    ensure_path,
    grow_path_from_identify,
    seed_taxonomy,
    serialize_tree,
)


@pytest.fixture
def seeded(db):
    seed_taxonomy(force=True)
    return TaxonomyNode.objects.count()


def test_seed_idempotent_and_expected_branches(seeded):
    first = seeded
    second = seed_taxonomy(force=True)
    assert TaxonomyNode.objects.count() == first
    assert second >= 5

    paths = set(TaxonomyNode.objects.values_list("path", flat=True))
    assert f"{MAIN_PAPER}/Goldback" in paths
    assert f"{MAIN_PAPER}/Silverback" in paths
    assert f"{MAIN_COINS}/Flip-2x2" in paths
    assert f"{MAIN_COINS}/World" in paths
    assert f"{MAIN_COINS}/World/United States" in paths
    assert f"{MAIN_CARDS}/Frack" in paths
    assert f"{MAIN_CARDS}/Trading/Baseball" in paths
    assert f"{MAIN_BARS}/Geiger Edelmetalle" in paths
    assert f"{MAIN_BARS}/Valcambi" in paths

    mains = TaxonomyNode.objects.filter(kind=TaxonomyNode.Kind.MAIN).count()
    assert mains >= 5


def test_seed_command_idempotent(db):
    call_command("seed_taxonomy")
    n1 = TaxonomyNode.objects.count()
    call_command("seed_taxonomy")
    assert TaxonomyNode.objects.count() == n1


def test_taxonomy_tree_and_filter_api(api_client, user_a, seeded):
    user, ws, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    tree = api_client.get("/api/v1/catalog/taxonomy/tree", **headers)
    assert tree.status_code == 200
    body = tree.json()
    assert isinstance(body, list)
    names = {n["name"] for n in body}
    assert MAIN_COINS in names
    assert MAIN_PAPER in names
    coins = next(n for n in body if n["name"] == MAIN_COINS)
    assert coins["child_count"] >= 1
    assert any(c["name"] == "Flip-2x2" for c in coins["children"])

    coin = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="Morgan Dollar",
        country="United States",
        sort_category=CollectionItem.SortCategory.COIN,
        sort_subcategory="United States",
        taxonomy_path=f"{MAIN_COINS}/United States",
    )
    geiger = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="Geiger Square",
        mint_or_refiner="Geiger",
        sort_category=CollectionItem.SortCategory.BAR,
        sort_subcategory="Geiger Edelmetalle",
        taxonomy_path=f"{MAIN_BARS}/Geiger Edelmetalle",
    )
    CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.CARD,
        title="Other card",
        sort_category=CollectionItem.SortCategory.CARD,
        taxonomy_path=f"{MAIN_CARDS}/Trading/Pokemon",
    )

    filtered = api_client.get(
        f"/api/v1/catalog/items?taxonomy_path={quote(MAIN_BARS)}",
        **headers,
    )
    assert filtered.status_code == 200
    ids = {row["id"] for row in filtered.json()}
    assert str(geiger.id) in ids
    assert str(coin.id) not in ids

    nested = api_client.get(
        f"/api/v1/catalog/items?taxonomy_path={MAIN_CARDS}/Trading",
        **headers,
    )
    assert nested.status_code == 200
    assert len(nested.json()) == 1


def test_backfill_coins_bars_cards(db, user_a, seeded):
    _, ws, _ = user_a
    us_coin = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="Peace Dollar",
        sort_category=CollectionItem.SortCategory.COIN,
        sort_subcategory="United States",
    )
    geiger = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.BAR,
        title="Geiger 10oz",
        mint_or_refiner="Geiger Edelmetalle",
        sort_category=CollectionItem.SortCategory.BAR,
        sort_subcategory="Geiger Edelmetalle",
    )
    poke = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.CARD,
        title="Charizard",
        attributes={"card_game": "Pokemon"},
        sort_category=CollectionItem.SortCategory.CARD,
        sort_subcategory="Pokémon",
    )
    goldback = CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.PAPER,
        title="Utah Goldback",
        sort_category=CollectionItem.SortCategory.PAPER,
        sort_subcategory="United States",
    )

    for item in (us_coin, geiger, poke, goldback):
        assignment = backfill_item_from_sort(item)
        assert assignment is not None
        apply_assignment(item, assignment)
        item.save()

    us_coin.refresh_from_db()
    geiger.refresh_from_db()
    poke.refresh_from_db()
    goldback.refresh_from_db()

    assert us_coin.taxonomy_path in {
        f"{MAIN_COINS}/United States",
        f"{MAIN_COINS}/World/United States",
    }
    assert geiger.taxonomy_path == f"{MAIN_BARS}/Geiger Edelmetalle"
    assert poke.taxonomy_path.startswith(f"{MAIN_CARDS}/")
    assert goldback.taxonomy_path == f"{MAIN_PAPER}/Goldback"
    assert us_coin.sort_category == CollectionItem.SortCategory.COIN
    assert geiger.sort_category == CollectionItem.SortCategory.BAR


def test_backfill_command(db, user_a, seeded):
    _, ws, _ = user_a
    CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.COIN,
        title="Maple",
        sort_category=CollectionItem.SortCategory.COIN,
        sort_subcategory="Canada",
    )
    call_command("backfill_taxonomy_paths")
    item = CollectionItem.objects.get(title="Maple")
    assert item.taxonomy_path
    assert "Canada" in item.taxonomy_path


def test_create_item_accepts_taxonomy_path(api_client, user_a, seeded):
    _, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    path = f"{MAIN_COINS}/United States"
    res = api_client.post(
        "/api/v1/catalog/items",
        data={
            "title": "Slabbed Morgan",
            "category": CollectionItem.Category.COIN,
            "grading_service": CollectionItem.GradingService.PCGS,
            "cert_number": "12345678",
            "grade": "MS65",
            "intake_source": CollectionItem.IntakeSource.CAMERA,
            "taxonomy_path": path,
            "auto_appraise": False,
        },
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["taxonomy_path"] == path
    item = CollectionItem.objects.get(id=body["id"])
    assert item.taxonomy_path == path
    assert item.sort_override is True


def test_grow_path_grounded_vs_ungrounded(seeded):
    before = TaxonomyNode.objects.count()
    grounded = grow_path_from_identify(
        [MAIN_COINS, "World", "Japan"],
        grounded=True,
    )
    assert grounded is not None
    assert grounded.path == f"{MAIN_COINS}/World/Japan"
    assert TaxonomyNode.objects.count() == before + 1

    ungrounded = grow_path_from_identify(
        [MAIN_COINS, "World", "Atlantis"],
        grounded=False,
    )
    assert ungrounded is not None
    assert ungrounded.path == f"{MAIN_COINS}/World"
    assert not TaxonomyNode.objects.filter(path=f"{MAIN_COINS}/World/Atlantis").exists()


def test_serialize_tree_shape(seeded):
    tree = serialize_tree()
    assert tree
    assert "path" in tree[0]
    assert "children" in tree[0]
