"""Tests for expand-static-guru-corpus: guru packs, world rows, collection derive, cards."""

from __future__ import annotations

import pytest

from apps.catalog.collection_completeness import seed_core_collection_packs
from apps.catalog.collection_models import CollectionPack
from apps.catalog.models import CollectionItem, StaticCardSpec, StaticNumismaticSpec
from apps.catalog.reference_catalog import match_static_reference
from apps.catalog.reference_sync import get_reference_coverage_status, seed_static_reference_catalog


@pytest.mark.django_db
def test_guru_us_and_world_rows_load():
    seed_static_reference_catalog()
    assert StaticNumismaticSpec.objects.filter(ref_key__startswith="us_lincoln_mem_").count() >= 100
    assert StaticNumismaticSpec.objects.filter(ref_key__startswith="us_jefferson_").count() >= 100
    assert StaticNumismaticSpec.objects.filter(series="American Gold Eagle").count() >= 100
    assert StaticNumismaticSpec.objects.filter(ref_key__startswith="ca_maple_ag_").count() >= 30
    assert StaticNumismaticSpec.objects.filter(ref_key__startswith="mx_libertad_ag_").count() >= 30
    assert StaticNumismaticSpec.objects.filter(ref_key__startswith="za_krugerrand_").count() >= 40
    assert StaticNumismaticSpec.objects.filter(extra_specs__constitutional=True).count() >= 5


@pytest.mark.django_db
def test_match_memorial_and_maple_offline():
    seed_static_reference_catalog()
    mem = match_static_reference("1960-D LINCOLN MEMORIAL CENT", {"year": "1960"})
    assert mem is not None
    assert mem["matched"] is True
    assert "MEMORIAL" in (mem["candidate"].get("series") or "").upper()

    maple = match_static_reference("2020 CANADIAN SILVER MAPLE LEAF 1 OZ", {"year": "2020"})
    assert maple is not None
    assert maple["matched"] is True
    assert "MAPLE" in (maple["candidate"].get("series") or maple["specs"].get("series") or "").upper()


@pytest.mark.django_db
def test_pokemon_base_checklist_and_collection_pack():
    seed_static_reference_catalog()
    assert StaticCardSpec.objects.filter(ref_key="pokemon_base1_4", card_name__icontains="Charizard").exists()
    assert StaticCardSpec.objects.filter(set_name="Base Set").exclude(card_number="SET_INDEX").count() >= 100
    seed_core_collection_packs()
    card_packs = CollectionPack.objects.filter(category=CollectionPack.Category.CARD)
    assert card_packs.exists()
    base = next((p for p in card_packs if "base" in p.set_key or "pokémon" in p.name.lower() or "pokemon" in p.name.lower()), None)
    assert base is not None
    assert base.slots.count() >= 50


@pytest.mark.django_db
def test_completeness_full_wheat_gaps(user_a):
    _user, workspace, _token = user_a
    seed_core_collection_packs()
    CollectionItem.objects.create(
        workspace=workspace,
        title="1909 Lincoln Wheat Cent",
        category=CollectionItem.Category.COIN,
        series="Lincoln Wheat",
        year="1909",
        mint_mark="",
    )
    from apps.catalog.collection_completeness import build_collection_completeness

    report = build_collection_completeness(workspace)
    lincoln = next(c for c in report["collections"] if c["set_key"] == "lincoln-wheat-cents")
    assert lincoln["total"] >= 50
    assert lincoln["missing"]
    assert lincoln["total"] > lincoln["owned"]


@pytest.mark.django_db
def test_coverage_includes_collection_packs_domain():
    status = get_reference_coverage_status()
    assert "collection_packs" in status["domains"]
    assert "min_rows" not in status["domains"]["collection_packs"]
    assert status["domains"]["collection_packs"]["checklists"]
    seed_static_reference_catalog()
    status2 = get_reference_coverage_status()
    assert status2["domains"]["collection_packs"]["complete"] is True
