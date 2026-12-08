"""Tests for thorough-item-enrichment-persistence / item-reference-hydration."""

from __future__ import annotations

import json

import pytest
from django.core.management import call_command

from apps.catalog.hydration import hydrate_from_static_match, hydrate_item_from_sources
from apps.catalog.models import CollectionItem
from apps.catalog.reference_sync import seed_static_reference_catalog


@pytest.mark.django_db
def test_hydrate_static_over_ai_and_preserve_user(user_a):
    _user, workspace, _token = user_a
    seed_static_reference_catalog()
    item = CollectionItem.objects.create(
        workspace=workspace,
        title="1893-S Morgan Silver Dollar",
        category="COIN",
        year="1893",
        series="Morgan Dollar",
        mint_mark="S",
        denomination="$1",
        mintage=1,
        specs_provenance={"mintage": "USER"},
    )
    # USER mintage preserved; key date / diameter filled from static
    from apps.catalog.reference_catalog import match_static_reference

    match = match_static_reference("1893-S MORGAN SILVER DOLLAR", {"year": "1893"})
    assert match and match["matched"]
    hydrate_from_static_match(item, match, save=True)
    item.refresh_from_db()
    assert item.mintage == 1
    assert item.is_key_date is True
    assert item.specs_provenance.get("is_key_date") == "STATIC"
    assert item.diameter_mm is not None

    # AI cannot overwrite static diameter
    hydrate_item_from_sources(
        item,
        [("AI", {"diameter_mm": "1.00", "mintage": 999})],
        save=True,
    )
    item.refresh_from_db()
    assert item.mintage == 1
    assert str(item.diameter_mm) != "1.00"


@pytest.mark.django_db
def test_ambiguous_varieties_do_not_invent_vam(user_a):
    _user, workspace, _token = user_a
    item = CollectionItem.objects.create(
        workspace=workspace,
        title="1878 Morgan Dollar",
        category="COIN",
        year="1878",
        series="Morgan Dollar",
    )
    hydrate_item_from_sources(
        item,
        [
            (
                "STATIC",
                {
                    "variety_candidates": [
                        {"ref_key": "a", "title": "VAM-1", "catalog_numbers": {"VAM": "VAM-1"}},
                        {"ref_key": "b", "title": "VAM-2", "catalog_numbers": {"VAM": "VAM-2"}},
                    ]
                },
            )
        ],
        save=True,
    )
    item.refresh_from_db()
    assert item.vam_number == ""
    assert len((item.attributes or {}).get("variety_candidates") or []) == 2


@pytest.mark.django_db
def test_unambiguous_variety_fills_attribution(user_a):
    _user, workspace, _token = user_a
    item = CollectionItem.objects.create(
        workspace=workspace,
        title="1955 DDO",
        category="COIN",
        year="1955",
    )
    hydrate_item_from_sources(
        item,
        [
            (
                "STATIC",
                {
                    "variety_candidates": [
                        {
                            "ref_key": "us_variety_lincoln_1955_ddo",
                            "title": "1955 Doubled Die Obverse Lincoln Cent",
                            "catalog_numbers": {"FS": "FS-101"},
                            "error_type": "doubled_die_obverse",
                        }
                    ]
                },
            )
        ],
        save=True,
    )
    item.refresh_from_db()
    assert item.fs_number == "FS-101"
    assert item.error_type == "doubled_die_obverse"


@pytest.mark.django_db
def test_create_item_hydrates_and_exposes_fields(api_client, user_a):
    _user, _workspace, token = user_a
    seed_static_reference_catalog()
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    res = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps(
            {
                "title": "1893-S Morgan Silver Dollar",
                "category": "COIN",
                "year": "1893",
                "mint_mark": "S",
                "series": "Morgan Dollar",
                "denomination": "$1",
                "auto_appraise": False,
                "intake_source": "CAMERA",
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert res.status_code == 201, res.content
    body = res.json()
    assert body["is_key_date"] is True
    assert body["mintage"] == 100000
    assert "vam_number" in body
    assert "friedberg_number" in body
    assert "fancy_serial_tags" in body
    assert "variety_candidates" in body


@pytest.mark.django_db
def test_patch_variety_and_friedberg_round_trip(api_client, user_a):
    _user, _workspace, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    create = api_client.post(
        "/api/v1/catalog/items",
        data=json.dumps({"title": "Test Note", "category": "PAPER", "auto_appraise": False}),
        content_type="application/json",
        **headers,
    )
    assert create.status_code == 201, create.content
    item_id = create.json()["id"]
    patch = api_client.patch(
        f"/api/v1/catalog/items/{item_id}",
        data=json.dumps(
            {
                "friedberg_number": "Fr. 1600",
                "fancy_serial_tags": ["RADAR", "STAR"],
                "vam_number": "VAM-1",
            }
        ),
        content_type="application/json",
        **headers,
    )
    assert patch.status_code == 200, patch.content
    body = patch.json()
    assert body["friedberg_number"] == "Fr. 1600"
    assert "RADAR" in body["fancy_serial_tags"]
    assert body["vam_number"] == "VAM-1"


@pytest.mark.django_db
def test_backfill_command_fills_empty_mintage(user_a, capsys):
    _user, workspace, _token = user_a
    seed_static_reference_catalog()
    item = CollectionItem.objects.create(
        workspace=workspace,
        title="1893-S Morgan Silver Dollar",
        category="COIN",
        year="1893",
        mint_mark="S",
        series="Morgan Dollar",
        denomination="$1",
    )
    assert item.mintage is None
    call_command("hydrate_collection_items", workspace_id=str(workspace.id), dry_run=True)
    out = capsys.readouterr().out
    assert "dry-run" in out.lower() or "Hydration" in out
    call_command("hydrate_collection_items", workspace_id=str(workspace.id))
    item.refresh_from_db()
    assert item.mintage == 100000
    assert item.is_key_date is True


@pytest.mark.django_db
def test_hydrate_paper_serial_cards_and_transition(user_a):
    _user, workspace, _token = user_a
    paper = CollectionItem.objects.create(
        workspace=workspace,
        title="1935A $1 Silver Certificate",
        category="PAPER",
        serial_number="A12345678*",
        friedberg_number="",
    )
    hydrate_item_from_sources(
        paper,
        [
            (
                "STATIC",
                {
                    "catalog_number": "Fr. 1600",
                    "serial_analysis": {"patterns": ["RADAR"], "is_star_note": True},
                    "fancy_serial_tags": ["LADDER"],
                },
            )
        ],
        save=True,
    )
    paper.refresh_from_db()
    assert "RADAR" in (paper.fancy_serial_tags or []) or "STAR" in [t.upper() for t in (paper.fancy_serial_tags or [])]
    assert "STAR" in [str(t).upper() for t in (paper.fancy_serial_tags or [])]

    # FR lift from catalog_number via hydrate_from_static_match
    match = {
        "matched": True,
        "key": "us_fr_1600",
        "candidate": {},
        "specs": {"catalog_number": "Fr. 1600", "pick_number": "P-416"},
    }
    hydrate_from_static_match(paper, match, save=True)
    paper.refresh_from_db()
    assert paper.friedberg_number.startswith("Fr")
    assert paper.catalog_numbers.get("static_ref_key") == "us_fr_1600"

    card = CollectionItem.objects.create(workspace=workspace, title="Charizard", category="CARD", series="")
    hydrate_item_from_sources(
        card,
        [
            (
                "STATIC",
                {
                    "set_name": "Base Set",
                    "set_code": "BS",
                    "card_number": "4/102",
                    "card_game": "Pokémon",
                    "rarity": "Holo Rare",
                    "external_ids": {"psa": "123"},
                },
            )
        ],
        save=True,
    )
    card.refresh_from_db()
    assert (card.attributes or {}).get("set_name") == "Base Set"
    assert card.series == "Base Set"
    assert card.catalog_numbers.get("psa") == "123"

    # USER card field preserved; transition metal composition
    coin = CollectionItem.objects.create(
        workspace=workspace,
        title="1943 Cent",
        category="COIN",
        composition="",
        attributes={"set_name": "KeepMe"},
        specs_provenance={"set_name": "USER"},
    )
    hydrate_item_from_sources(
        coin,
        [
            (
                "STATIC",
                {
                    "set_name": "Overwrite",
                    "transition_metal": {"composition": "Zinc-coated steel"},
                    "is_key_date": False,
                    "variety_candidates": [{"title": "only", "catalog_numbers": {"VAM": "VAM-9"}}],
                },
            )
        ],
        save=True,
    )
    coin.refresh_from_db()
    assert (coin.attributes or {}).get("set_name") == "KeepMe"
    assert "Zinc" in (coin.composition or "")
    assert coin.vam_number == "VAM-9"


@pytest.mark.django_db
def test_hydrate_command_paper_serial_path(user_a, capsys):
    _user, workspace, _token = user_a
    seed_static_reference_catalog()
    CollectionItem.objects.create(
        workspace=workspace,
        title="Star Note",
        category="PAPER",
        serial_number="A00000001*",
        series="Silver Certificate",
    )
    call_command("hydrate_collection_items", workspace_id=str(workspace.id), dry_run=True)
    out = capsys.readouterr().out
    assert "Hydration complete" in out


def test_hydration_helpers_edge_branches(user_a):
    from apps.catalog.hydration import _empty, _set_if_allowed

    _user, workspace, _token = user_a
    item = CollectionItem.objects.create(workspace=workspace, title="Edge", category="COIN", is_key_date=False)
    # is_key_date already in provenance → False is not treated as unset
    assert _empty(False, field="is_key_date", provenance={"is_key_date": "USER"}) is False
    assert _set_if_allowed(item, "is_key_date", None, "STATIC", {}) is False

    # empty payload skipped; non-AI provenance blocks card attr overwrite
    hydrate_item_from_sources(
        item,
        [
            ("", {}),
            (
                "PCGS",
                {"set_name": "Keep", "card_game": "Pokémon"},
            ),
            (
                "NUMISTA",
                {"set_name": "Overwrite", "card_game": "Magic"},
            ),
        ],
        save=True,
    )
    item.refresh_from_db()
    assert (item.attributes or {}).get("set_name") == "Keep"

    # Lift candidate fields when specs omit them; catalog_numbers already present
    hydrate_from_static_match(
        item,
        {
            "matched": True,
            "key": "lifted_key",
            "candidate": {"mintage": 55, "composition": "Cu"},
            "specs": {"catalog_numbers": {"existing": "1"}},
        },
        save=True,
    )
    item.refresh_from_db()
    assert item.mintage == 55
    assert item.catalog_numbers.get("existing") == "1"
    assert "static_ref_key" not in (item.catalog_numbers or {})
