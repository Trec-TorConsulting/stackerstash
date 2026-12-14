from __future__ import annotations

import json
from unittest.mock import MagicMock, patch

import pytest

from apps.accounts.models import ProviderCredential, User, Workspace
from apps.catalog.auto_sort import (
    classify_and_save_item,
    classify_item_deterministic,
    enqueue_item_auto_sort,
    enqueue_workspace_resort,
)
from apps.catalog.models import CollectionItem


@pytest.fixture
def workspace(db):
    user = User.objects.create_user(email="sorter@example.com", password="pw")
    return Workspace.objects.create(name="Sort Lab", slug="sort-lab", owner=user)


def test_coin_2x2_note_sorts_under_flip_and_plain_cent_keeps_country(workspace):
    from apps.catalog.taxonomy import MAIN_COINS

    housed = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="1979 Lincoln Memorial Cent",
        country="United States",
        notes="Housed in a 2x2.",
    )
    plain = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="1979 Lincoln Memorial Cent",
        country="United States",
        notes="",
    )
    housed_res = classify_item_deterministic(housed)
    plain_res = classify_item_deterministic(plain)
    assert housed_res.sort_category == "COIN"
    assert housed_res.taxonomy_segments[:2] == (MAIN_COINS, "Flip-2x2")
    assert "Flip-2x2" not in plain_res.taxonomy_segments
    assert "United States" in plain_res.taxonomy_segments


def test_deterministic_coins_country_and_ancient(workspace):
    us_coin = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="1921 Morgan Dollar",
        country="USA",
    )
    res = classify_item_deterministic(us_coin)
    assert res.sort_category == "COIN"
    assert res.sort_subcategory == "United States"

    mx_coin = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="2023 Silver Libertad 1 oz",
        country="mex",
    )
    res_mx = classify_item_deterministic(mx_coin)
    assert res_mx.sort_category == "COIN"
    assert res_mx.sort_subcategory == "Mexico"

    ancient_coin = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="Julius Caesar Denarius",
        country="Roman Republic",
        year="44 BC",
    )
    res_anc = classify_item_deterministic(ancient_coin)
    assert res_anc.sort_category == "COIN"
    assert res_anc.sort_subcategory == "Ancient"


def test_deterministic_slabs_map_to_underlying_type(workspace):
    coin_slab = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PCGS,
        title="2021-W American Silver Eagle MS70",
    )
    res_coin = classify_item_deterministic(coin_slab)
    assert res_coin.sort_category == "COIN"
    assert res_coin.sort_subcategory == "United States"

    paper_slab = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PMG,
        title="1923 $1 Silver Certificate Horse Blanket",
        country="US",
    )
    res_paper = classify_item_deterministic(paper_slab)
    assert res_paper.sort_category == "PAPER"
    assert res_paper.sort_subcategory == "United States"


def test_deterministic_bars_and_rounds_by_mint_or_pourer(workspace):
    geiger = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.BAR,
        title="100g Silver Square",
        mint_or_refiner="Geiger",
    )
    assert classify_item_deterministic(geiger).sort_subcategory == "Geiger Edelmetalle"

    engelhard = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.BAR,
        title="10 oz Engelhard Poured Loaf Bar",
    )
    assert classify_item_deterministic(engelhard).sort_subcategory == "Engelhard"

    poured = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.BAR,
        title="5 oz Hand Poured Silver Ripple Bar",
    )
    assert classify_item_deterministic(poured).sort_subcategory == "Hand-Poured"

    boutique = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.BAR,
        title="2 oz Silver Bar",
        mint_or_refiner="Bison Bullion",
    )
    assert classify_item_deterministic(boutique).sort_subcategory == "Bison Bullion"


def test_uncategorized_fallback(workspace):
    mystery = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="Unidentified Token",
    )
    res = classify_item_deterministic(mystery)
    assert res.sort_category == "COIN"
    assert res.sort_subcategory == "Uncategorized"


def test_auto_sort_static_and_unmatched_edges(workspace):
    # 1. Lines 317 and 348: slab without static match & series country hint
    with patch("apps.catalog.auto_sort.match_static_reference", return_value=None):
        slab_item = CollectionItem(
            workspace=workspace,
            category=CollectionItem.Category.SLAB,
            title="Non-matching slab token",
        )
        assert classify_item_deterministic(slab_item).sort_category == "COIN"

        series_hint_item = CollectionItem(
            workspace=workspace,
            category=CollectionItem.Category.COIN,
            title="Unknown Series Lot",
            series="kangaroo",
        )
        assert classify_item_deterministic(series_hint_item).sort_subcategory == "Australia"

    # 2. Lines 405-406 (CARD in Tier 0) and 411-412 (BAR in Tier 0)
    card_mock = {
        "candidate": {"category": "CARD", "series": "Pokémon Base Set"},
    }
    with patch("apps.catalog.auto_sort.match_static_reference", return_value=card_mock):
        card_item = CollectionItem(workspace=workspace, title="Charizard Card")
        res_card = classify_item_deterministic(card_item)
        assert res_card.sort_category == "CARD"
        assert res_card.sort_subcategory == "Pokémon Base Set"

    bar_mock = {
        "candidate": {"category": "BAR", "mint_or_refiner": "Engelhard"},
    }
    with patch("apps.catalog.auto_sort.match_static_reference", return_value=bar_mock):
        bar_item = CollectionItem(workspace=workspace, title="Vintage Bar")
        res_bar = classify_item_deterministic(bar_item)
        assert res_bar.sort_category == "BAR"
        assert res_bar.sort_subcategory == "Engelhard"


@pytest.mark.django_db
def test_local_ollama_fallback_and_override_protection(workspace):
    cred = ProviderCredential(
        workspace=workspace,
        provider=ProviderCredential.Provider.OLLAMA_URL,
    )
    cred.set_secret("http://localhost:11434")
    cred.save()

    item = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="1798 8 Reales",
    )

    mock_resp = MagicMock()
    mock_resp.json.return_value = {"response": '{"subcategory": "Mexico"}'}
    mock_resp.raise_for_status.return_value = None

    with patch("apps.catalog.auto_sort.httpx.Client") as mock_client_cls:
        mock_client = mock_client_cls.return_value.__enter__.return_value
        mock_client.post.return_value = mock_resp
        updated = classify_and_save_item(item.id, use_ollama=True)

    assert updated is True
    item.refresh_from_db()
    assert item.sort_category == "COIN"
    assert item.sort_subcategory == "Mexico"

    # Manual override must not be overwritten
    item.sort_subcategory = "Spanish Colonial"
    item.sort_override = True
    item.save()

    assert classify_and_save_item(item.id, use_ollama=True) is False
    item.refresh_from_db()
    assert item.sort_subcategory == "Spanish Colonial"


@pytest.mark.django_db
def test_enqueue_respects_workspace_setting_and_resort(workspace, django_capture_on_commit_callbacks):
    workspace.auto_sort_enabled = False
    workspace.save()

    item_disabled = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.COIN,
        title="2020 American Silver Eagle",
    )
    with patch("apps.catalog.auto_sort._dispatch_background") as mock_dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            enqueue_item_auto_sort(item_disabled)
        mock_dispatch.assert_not_called()

    workspace.auto_sort_enabled = True
    workspace.save()

    with patch("apps.catalog.auto_sort._dispatch_background") as mock_dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            enqueue_item_auto_sort(item_disabled)
        mock_dispatch.assert_called_once()

    pinned = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.BAR,
        title="10 oz Geiger Bar",
        sort_category="BAR",
        sort_subcategory="Custom Vault",
        sort_override=True,
    )
    with patch("apps.catalog.auto_sort._dispatch_background") as mock_dispatch:
        with django_capture_on_commit_callbacks(execute=True):
            queued = enqueue_workspace_resort(workspace.id)
        assert queued == 1
        mock_dispatch.assert_called_once()
    assert pinned.sort_override is True


@pytest.mark.django_db
def test_workspace_settings_and_catalog_auto_sort_apis(api_client, user_a):
    _, ws_a, token_a = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token_a}"}

    # 1. Workspace settings GET & PATCH auto_sort_enabled
    res = api_client.get("/api/v1/settings/workspace", **headers)
    assert res.status_code == 200
    assert res.json()["auto_sort_enabled"] is True

    res_patch = api_client.patch(
        "/api/v1/settings/workspace",
        data=json.dumps({"auto_sort_enabled": False}),
        content_type="application/json",
        **headers,
    )
    assert res_patch.status_code == 200
    assert res_patch.json()["auto_sort_enabled"] is False
    ws_a.refresh_from_db()
    assert ws_a.auto_sort_enabled is False

    # 2. Catalog items filtering by sort_category, sort_subcategory, graded
    slab = CollectionItem.objects.create(
        workspace=ws_a,
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PCGS,
        title="1921 Morgan Dollar",
        sort_category="COIN",
        sort_subcategory="United States",
    )
    raw_mx = CollectionItem.objects.create(
        workspace=ws_a,
        category=CollectionItem.Category.COIN,
        title="2022 Libertad",
        sort_category="COIN",
        sort_subcategory="Mexico",
    )

    list_graded = api_client.get("/api/v1/catalog/items?sort_category=COIN&graded=true", **headers)
    assert list_graded.status_code == 200
    graded_ids = [i["id"] for i in list_graded.json()]
    assert str(slab.id) in graded_ids
    assert str(raw_mx.id) not in graded_ids
    assert list_graded.json()[0]["is_graded"] is True

    list_mx = api_client.get(
        "/api/v1/catalog/items?sort_category=COIN&sort_subcategory=Mexico", **headers
    )
    assert list_mx.status_code == 200
    assert [i["id"] for i in list_mx.json()] == [str(raw_mx.id)]

    # 3. Manual override via PATCH & reset to auto-sort
    patch_item = api_client.patch(
        f"/api/v1/catalog/items/{raw_mx.id}",
        data=json.dumps({"sort_subcategory": "Custom Mexico"}),
        content_type="application/json",
        **headers,
    )
    assert patch_item.status_code == 200
    assert patch_item.json()["sort_subcategory"] == "Custom Mexico"
    assert patch_item.json()["sort_override"] is True

    # 4. On-demand resort skips pinned item (only 1 unpinned item: slab)
    with patch("apps.catalog.auto_sort._dispatch_background"):
        resort_res = api_client.post("/api/v1/catalog/items/resort", **headers)
    assert resort_res.status_code == 200
    assert resort_res.json()["queued_count"] == 1

    # Reset override
    reset_res = api_client.patch(
        f"/api/v1/catalog/items/{raw_mx.id}",
        data=json.dumps({"sort_override": False}),
        content_type="application/json",
        **headers,
    )
    assert reset_res.status_code == 200
    assert reset_res.json()["sort_override"] is False


def test_trading_card_auto_sort_and_franchises(workspace):
    raw_pokemon = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.CARD,
        title="Charizard 4/102 Base Set",
        attributes={"card_game": "Pokémon", "set_name": "Base Set"},
    )
    res_poke = classify_item_deterministic(raw_pokemon)
    assert res_poke.sort_category == CollectionItem.SortCategory.CARD
    assert res_poke.sort_subcategory == "Pokémon"

    psa_slab = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PSA,
        grade="10",
        title="2023 Topps Chrome Shohei Ohtani Baseball #1",
    )
    res_baseball = classify_item_deterministic(psa_slab)
    assert res_baseball.sort_category == CollectionItem.SortCategory.CARD
    assert res_baseball.sort_subcategory == "Sports — Baseball"

    mtg_card = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.CARD,
        title="Black Lotus",
        attributes={"card_game": "MTG"},
    )
    assert classify_item_deterministic(mtg_card).sort_subcategory == "Magic: The Gathering"

    unknown_card = CollectionItem(
        workspace=workspace,
        category=CollectionItem.Category.CARD,
        title="Mystery Promo Card",
    )
    res_unknown = classify_item_deterministic(unknown_card)
    assert res_unknown.sort_category == CollectionItem.SortCategory.CARD
    assert res_unknown.sort_subcategory == "Other Cards"


@pytest.mark.django_db
def test_trading_card_manual_override_preserved(workspace):
    card = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.SLAB,
        grading_service=CollectionItem.GradingService.PSA,
        grade="9",
        title="1999 Base Set Blastoise",
        attributes={"card_game": "Pokémon"},
        sort_category=CollectionItem.SortCategory.CARD,
        sort_subcategory="WOTC Vintage",
        sort_override=True,
    )
    assert classify_and_save_item(card.id, use_ollama=False) is False
    card.refresh_from_db()
    assert card.sort_subcategory == "WOTC Vintage"


@pytest.mark.django_db
def test_secondary_vault_inherits_owner_ollama_config_and_supports_override():
    from apps.accounts.models import WorkspaceMembership
    from apps.catalog.auto_sort import _get_workspace_ollama_config

    owner = User.objects.create_user(email="ollama_owner@example.com", password="pw")
    default_ws = Workspace.objects.create(
        name="Primary Vault", slug="primary-ollama", owner=owner, is_default=True
    )
    secondary_ws = Workspace.objects.create(
        name="Secondary Vault", slug="secondary-ollama", owner=owner, is_default=False
    )
    WorkspaceMembership.objects.create(workspace=default_ws, user=owner)
    WorkspaceMembership.objects.create(workspace=secondary_ws, user=owner)

    url_cred = ProviderCredential(workspace=default_ws, provider=ProviderCredential.Provider.OLLAMA_URL)
    url_cred.set_secret("http://ollama.local:11434/")
    url_cred.save()
    model_cred = ProviderCredential(workspace=default_ws, provider=ProviderCredential.Provider.OLLAMA_MODEL)
    model_cred.set_secret("qwen2.5:7b")
    model_cred.save()

    url, model = _get_workspace_ollama_config(secondary_ws.id)
    assert url == "http://ollama.local:11434"
    assert model == "qwen2.5:7b"

    override = ProviderCredential(workspace=secondary_ws, provider=ProviderCredential.Provider.OLLAMA_MODEL)
    override.set_secret("llama3.2:latest")
    override.save()
    url2, model2 = _get_workspace_ollama_config(secondary_ws.id)
    assert url2 == "http://ollama.local:11434"
    assert model2 == "llama3.2:latest"


@pytest.mark.django_db
def test_auto_sort_remaining_categories_fallbacks_tasks_and_dispatch():
    from unittest.mock import MagicMock, patch

    from apps.catalog.auto_sort import (
        _classify_with_local_ollama,
        _determine_sort_category,
        _dispatch_background,
        _get_workspace_ollama_config,
        _normalize_country_or_era,
        _normalize_mint_or_pourer,
        classify_and_save_item,
        classify_item_deterministic,
        classify_item_task,
        enqueue_item_auto_sort,
        resort_workspace_task,
    )

    owner = User.objects.create_user(email="sort_edge@example.com", password="pw")
    ws = Workspace.objects.create(name="Edge Vault", slug="edge-vault", owner=owner)

    # _determine_sort_category OTHER item branching by keywords / grading
    assert (
        _determine_sort_category(CollectionItem(title="Pokemon Holo Foil Card", category="OTHER"))
        == CollectionItem.SortCategory.CARD
    )
    assert (
        _determine_sort_category(CollectionItem(title="Federal Reserve Banknote", category="OTHER"))
        == CollectionItem.SortCategory.PAPER
    )
    assert (
        _determine_sort_category(CollectionItem(title="10 oz Silver Bullion Bar", category="OTHER"))
        == CollectionItem.SortCategory.BAR
    )
    assert (
        _determine_sort_category(CollectionItem(title="1 oz Silver Round", category="OTHER"))
        == CollectionItem.SortCategory.ROUND
    )
    assert (
        _determine_sort_category(
            CollectionItem(title="Collectible Piece", category="OTHER", grading_service="PCGS")
        )
        == CollectionItem.SortCategory.COIN
    )
    assert (
        _determine_sort_category(CollectionItem(title="Display Box", category="OTHER"))
        == CollectionItem.SortCategory.OTHER
    )

    # Country fallback non-alias mixed case (line 338), mint uncategorized (line 361), OTHER classify (lines 391-393)
    assert _normalize_country_or_era(CollectionItem(title="Test", country="Fiji")) == "Fiji"
    assert _normalize_mint_or_pourer(CollectionItem(title="Mystery Block", category="BAR")) == "Uncategorized"
    other_res = classify_item_deterministic(CollectionItem(title="Mystery Token", category="OTHER"))
    assert other_res.sort_category == CollectionItem.SortCategory.OTHER
    assert other_res.sort_subcategory == "Uncategorized"

    # Missing workspace Ollama config (line 400) & Ollama HTTP exception (lines 448-450)
    assert _get_workspace_ollama_config("00000000-0000-0000-0000-000000000099") == (None, "llama3.2")
    item = CollectionItem.objects.create(workspace=ws, title="Mystery Token", category="OTHER")
    with patch("httpx.post", side_effect=RuntimeError("offline")):
        assert _classify_with_local_ollama(item, "http://localhost:11434", "llama3.2", "OTHER") is None

    # classify_item_task & resort_workspace_task
    assert classify_item_task(str(item.id)) is True
    assert resort_workspace_task(str(ws.id)) >= 1
    assert classify_and_save_item("00000000-0000-0000-0000-000000000099") is False

    # _dispatch_background celery delay branch vs thread branch & sort_override early return
    mock_fn = MagicMock()
    with patch("django.conf.settings.CELERY_BROKER_URL", "redis://localhost:6379/0"), patch(
        "django.conf.settings.CELERY_TASK_ALWAYS_EAGER", False
    ):
        _dispatch_background(mock_fn, str(item.id))
        mock_fn.delay.assert_called_once_with(str(item.id))

    with patch("django.conf.settings.CELERY_TASK_ALWAYS_EAGER", True):
        _dispatch_background(mock_fn, str(item.id))
        mock_fn.assert_called_once_with(str(item.id))

    # Exception in _dispatch_background celery block is logged without crashing
    mock_fn.delay.side_effect = RuntimeError("broker down")
    with patch("django.conf.settings.CELERY_TASK_ALWAYS_EAGER", False):
        _dispatch_background(mock_fn, str(item.id))

    pinned = CollectionItem.objects.create(
        workspace=ws, title="Pinned Coin", category="COIN", sort_override=True
    )
    enqueue_item_auto_sort(pinned)

    # Static match with PAPER candidate (lines 408-409)
    with patch("apps.catalog.auto_sort.match_static_reference", return_value={"candidate": {"category": "PAPER", "country": "United States"}}):
        paper_res = classify_item_deterministic(CollectionItem(title="1928 $1 Note", category="PAPER"))
        assert paper_res.sort_category == CollectionItem.SortCategory.PAPER
        assert paper_res.sort_subcategory == "United States"

    with patch("apps.catalog.auto_sort.match_static_reference", return_value={"candidate": {"category": "PAPER"}}):
        paper_res2 = classify_item_deterministic(CollectionItem(title="1928 $1 Note", category="PAPER"))
        assert paper_res2.sort_category == CollectionItem.SortCategory.PAPER
        assert paper_res2.sort_subcategory == "United States"


@pytest.mark.django_db
def test_taxonomy_path_branches_and_override(workspace):
    from apps.catalog.taxonomy import MAIN_BARS, MAIN_CARDS, MAIN_COINS, MAIN_PAPER, seed_taxonomy

    seed_taxonomy(force=True)

    cases = [
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.PAPER,
                title="Utah Goldback 1",
            ),
            (MAIN_PAPER, "Goldback"),
        ),
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.PAPER,
                title="Silverback Note",
            ),
            (MAIN_PAPER, "Silverback"),
        ),
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.FLIPPER,
                title="Lincoln Cent in Flip",
                country="USA",
            ),
            (MAIN_COINS, "Flip-2x2"),
        ),
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.CARD,
                title="Frack Pack Silver",
            ),
            (MAIN_CARDS, "Frack"),
        ),
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.CARD,
                title="2020 Topps Baseball Card",
                year="2020",
                attributes={"card_game": "baseball"},
            ),
            (MAIN_CARDS, "Trading", "Baseball"),
        ),
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.BAR,
                title="Geiger Square Bar",
                mint_or_refiner="Geiger",
            ),
            (MAIN_BARS, "Geiger Edelmetalle"),
        ),
        (
            CollectionItem(
                workspace=workspace,
                category=CollectionItem.Category.COIN,
                title="Mexican Libertad",
                country="Mexico",
            ),
            (MAIN_COINS, "World", "Mexico"),
        ),
    ]
    for item, expected_segs in cases:
        res = classify_item_deterministic(item)
        assert res.taxonomy_segments[: len(expected_segs)] == expected_segs, item.title

    saved = CollectionItem.objects.create(
        workspace=workspace,
        category=CollectionItem.Category.PAPER,
        title="Nevada Goldback",
    )
    assert classify_and_save_item(saved.id, use_ollama=False) is True
    saved.refresh_from_db()
    assert saved.taxonomy_path == f"{MAIN_PAPER}/Goldback"
    assert saved.sort_category == CollectionItem.SortCategory.PAPER

    saved.taxonomy_path = f"{MAIN_PAPER}/World/Canada"
    saved.sort_override = True
    saved.save(update_fields=["taxonomy_path", "sort_override", "updated_at"])
    assert classify_and_save_item(saved.id, use_ollama=False) is False
    saved.refresh_from_db()
    assert saved.taxonomy_path == f"{MAIN_PAPER}/World/Canada"

