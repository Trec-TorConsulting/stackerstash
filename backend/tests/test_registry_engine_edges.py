"""Edge-case coverage for registry matching, scoring, What-If slot picking, API validation and watcher."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.files.base import ContentFile

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem, ItemPhoto
from apps.registry import engine, wantlist
from apps.registry.models import (
    AlbumSlotAssignment,
    RegistryTemplate,
    UserAlbumSet,
    WantListItem,
)
from apps.registry.seeding import seed_registry_templates
from apps.registry.tasks import check_want_list_targets_task


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _post(client, url, token, body=None):
    return client.post(url, data=body or {}, content_type="application/json", **_h(token))


def _patch(client, url, token, body):
    return client.patch(url, data=body, content_type="application/json", **_h(token))


def _put(client, url, token, body):
    return client.put(url, data=body, content_type="application/json", **_h(token))


def _plus(user):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": PlanTier.PLUS,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _item(ws, **kw):
    kw.setdefault("category", CollectionItem.Category.COIN)
    kw.setdefault("title", "Item")
    return CollectionItem.objects.create(workspace=ws, **kw)


def _tpl(slug):
    seed_registry_templates()
    return RegistryTemplate.objects.get(slug=slug)


def _custom(user, ws, slots, name="Custom"):
    return UserAlbumSet.objects.create(workspace=ws, user=user, name=name, custom_slots_json=slots)


# ----------------------------------------------------------- pure functions


@pytest.mark.parametrize(
    ("text", "family", "expected"),
    [
        ("", "COIN", ""),
        ("Half Dollar", "COIN", "half_dollar"),
        ("50c", "COIN", "half_dollar"),
        ("half dime", "COIN", "half_dime"),
        ("2 cent", "COIN", "two_cent"),
        ("three-cent", "COIN", "three_cent"),
        ("Quarter", "COIN", "quarter"),
        ("10c", "COIN", "dime"),
        ("Nickel", "COIN", "nickel"),
        ("Penny", "COIN", "cent"),
        ("$1", "COIN", "dollar"),
        ("Silver Dollar", "COIN", "dollar"),
        ("Unknown thing", "COIN", ""),
        ("$5", "PAPER", "$5"),
        ("10 dollar", "PAPER", "$10"),
        ("Twenty", "PAPER", "$20"),
        ("Mystery", "PAPER", ""),
    ],
)
def test_denomination_key(text, family, expected):
    assert engine.denomination_key(text, family) == expected


def test_parse_grade_edges():
    assert engine.parse_grade_points("99", "COIN") is None
    assert engine.parse_grade_points("garbage", "COIN") is None
    assert engine.parse_grade_points("About Uncirculated", "COIN") == 55
    assert engine.normalize_mint("", "1881 S Morgan") == "S"
    assert engine.normalize_mint("", "Plain") == "P"
    assert engine.extract_year("no year") is None


@pytest.mark.django_db
def test_slot_matches_all_branches(user_a):
    _, ws, _ = user_a
    coin = _item(ws, title="1881-S Morgan Dollar", year="1881", mint_mark="S", denomination="Dollar")
    bar = _item(ws, title="1 oz bar", category=CollectionItem.Category.BAR)
    paper = _item(ws, title="1935 $1 Silver Certificate", category=CollectionItem.Category.PAPER, year="1935", denomination="$1")
    undated = _item(ws, title="Morgan Dollar", denomination="Dollar")
    m = engine.slot_matches

    assert m({}, coin) is None
    assert m({"year": 1881}, bar) is None
    assert m({"category": "CARD", "year": 1881}, coin) is None
    assert m({"category": "COIN", "year": 1881}, coin) == 2
    assert m({"year": 1881}, undated) is None
    assert m({"year": 1882}, coin) is None
    assert m({"year_min": 1900}, coin) is None
    assert m({"year_max": 1800}, coin) is None
    assert m({"year_min": 1800, "year_max": 1900}, coin) == 1
    assert m({"mint_mark": "O"}, coin) is None
    assert m({"mint_mark": "S"}, coin) == 1
    assert m({"denomination": "dime"}, coin) is None
    assert m({"denomination": "dollar"}, coin) == 1
    assert m({"exclude_keywords": ["morgan"], "year": 1881}, coin) is None
    assert m({"keywords_any": ["peace"]}, coin) is None
    assert m({"keywords_any": ["morgan"]}, coin) == 1
    assert m({"denomination": "$1", "category": "PAPER"}, paper) == 2
    assert m({"exclude_keywords": ["zzz"]}, coin) is None  # nothing positive matched


@pytest.mark.django_db
def test_card_matching_branches(user_a):
    _, ws, _ = user_a
    with_num = _item(
        ws,
        title="Blastoise",
        category=CollectionItem.Category.CARD,
        attributes={"card_game": "pokemon", "card_set": "Base Set", "card_number": "2/102"},
    )
    no_num = _item(
        ws,
        title="Base Set Blastoise holo",
        category=CollectionItem.Category.CARD,
        attributes={"card_game": "pokemon"},
    )
    other_set = _item(
        ws,
        title="Blastoise",
        category=CollectionItem.Category.CARD,
        attributes={"card_game": "pokemon", "card_set": "Jungle", "card_number": "2"},
    )
    base = {"category": "CARD", "card_set": "Base Set", "card_number": "2", "keywords_any": ["blastoise"]}
    assert engine.slot_matches(base, with_num) == 3
    assert engine.slot_matches(base, no_num) == 3  # matched by name fallback
    assert engine.slot_matches(base, other_set) is None
    assert engine.slot_matches({**base, "card_number": "3"}, with_num) is None
    assert engine.slot_matches({**base, "keywords_any": []}, no_num) is None
    assert engine.slot_matches({**base, "keywords_any": ["charizard"]}, no_num) is None
    assert engine.slot_matches({"category": "CARD", "card_number": "2"}, with_num) == 2
    assert engine.slot_matches({"category": "CARD", "card_set": "Base Set"}, with_num) == 2


@pytest.mark.django_db
def test_auto_match_clears_stale_auto_assignments(user_a):
    user, ws, _ = user_a
    coin = _item(ws, title="1881-S Morgan Dollar", year="1881", mint_mark="S", denomination="Dollar")
    album = UserAlbumSet.objects.create(workspace=ws, user=user, template=_tpl("morgan-dollars"), name="M")
    engine.auto_match_album(album)
    assert album.assignments.count() == 1
    CollectionItem.objects.filter(pk=coin.pk).update(status=CollectionItem.Status.SOLD)
    stats = engine.auto_match_album(album)
    assert stats["cleared"] == 1 and album.assignments.count() == 0
    assert engine.candidates_for_slot(album, 99999) == []
    _item(ws, title="Unrelated coin", year="1999", denomination="Dime")
    assert engine.candidates_for_slot(album, 1) == []


@pytest.mark.django_db
def test_thumbnails_prefer_primary_then_first_and_none(user_a):
    user, ws, _ = user_a
    item = _item(ws, title="1881-S Morgan Dollar", year="1881", mint_mark="S", denomination="Dollar")
    bare = _item(ws, title="1881 Morgan Dollar", year="1881", denomination="Dollar", grade="MS60")
    ItemPhoto.objects.create(workspace=ws, item=item, image=ContentFile(b"x", name="a.jpg"), is_primary=False)
    ItemPhoto.objects.create(workspace=ws, item=item, image=ContentFile(b"y", name="b.jpg"), is_primary=True)
    assert engine._thumb_url(bare) is None
    assert engine._thumb_url(item) is not None
    only = _item(ws, title="Other")
    ItemPhoto.objects.create(workspace=ws, item=only, image=ContentFile(b"z", name="c.jpg"))
    assert engine._thumb_url(only) is not None
    album = UserAlbumSet.objects.create(workspace=ws, user=user, template=_tpl("morgan-dollars"), name="M")
    engine.auto_match_album(album)
    rows = [r for r in engine.evaluate_album(album)["slots"] if r["status"] == "OWNED"]
    assert any(r["item"]["thumbnail_url"] for r in rows)


@pytest.mark.django_db
def test_what_if_slot_picking(user_a):
    user, ws, _ = user_a
    dansco = UserAlbumSet.objects.create(workspace=ws, user=user, template=_tpl("dansco-7070-us-type-set"), name="D")
    out = engine.simulate_what_if(
        dansco, {"title": "1955 Franklin Half Dollar", "year": "1955", "denomination": "Half Dollar", "grade": "MS65"}
    )
    assert out["slot_label"] == "Franklin Half Dollar (1948-1963)"
    # wrong denomination for year range is skipped; falls to the matching slot only
    out = engine.simulate_what_if(dansco, {"title": "1921 Peace Dollar", "year": "1921", "denomination": "Dollar", "grade": "MS64"})
    assert out["slot_label"] == "Peace Dollar (1921-1935)"

    cards = UserAlbumSet.objects.create(workspace=ws, user=user, template=_tpl("pokemon-base-set"), name="P")
    out = engine.simulate_what_if(
        cards,
        {"title": "Charizard", "card_number": "4", "grading_service": "PSA", "grade": "PSA 10", "cost": "5000"},
    )
    assert out["slot_label"] == "#4 Charizard" and out["projected"]["total_score"] == 70 * 2.0
    with pytest.raises(ValueError, match="Could not match"):
        engine.simulate_what_if(cards, {"title": "Mystery", "card_number": "9999"})

    empty_criteria = _custom(user, ws, [{"position": 1, "label": "Free form", "match_criteria": {}, "weight": 1}])
    with pytest.raises(ValueError, match="Could not match"):
        engine.simulate_what_if(empty_criteria, {"title": "x", "grade": "MS65"})
    assert engine.simulate_what_if(empty_criteria, {"slot_position": 1, "grade": "MS65"})["is_new_slot"] is True

    ranked = _custom(
        user,
        ws,
        [
            {"position": 1, "label": "Broad", "match_criteria": {"year_min": 2000}, "weight": 1},
            {"position": 2, "label": "Exact", "match_criteria": {"year": 2019}, "weight": 1},
            {"position": 3, "label": "Broader", "match_criteria": {"year_min": 1900}, "weight": 1},
            {"position": 4, "label": "No hits", "match_criteria": {"keywords_any": ["zzz"]}, "weight": 1},
        ],
    )
    assert engine.simulate_what_if(ranked, {"year": "2019", "grade": "MS65"})["slot_label"] == "Exact"


@pytest.mark.django_db
def test_custom_slot_definitions_default_label_and_position(user_a):
    user, ws, _ = user_a
    album = _custom(user, ws, [{}, {"label": "B", "position": 7, "weight": 2, "is_key_date": True}])
    defs = album.slot_definitions()
    assert defs[0]["label"] == "Slot 1" and defs[0]["position"] == 1
    assert defs[1]["position"] == 7 and defs[1]["is_key_date"] is True
    assert engine.evaluate_album(album)["summary"]["total_slots"] == 2


# ----------------------------------------------------------- API validation


@pytest.mark.django_db
def test_custom_slot_validation_errors(api_client, user_a):
    user, ws, token = user_a
    _plus(user)
    url = "/api/v1/registry/sets/"

    def create(slots, name="Set"):
        return _post(api_client, url, token, {"name": name, "custom_slots": slots})

    assert create([{"label": " "}]).status_code == 400
    assert create([{"label": "x", "weight": 0}]).status_code == 400
    assert create([{"label": "x", "weight": 11}]).status_code == 400
    assert create([{"label": "x", "match_criteria": {"year": "abc"}}]).status_code == 400
    assert create([{"label": "x"}] * 501).status_code == 400
    assert create([{"label": "x"}], name="  ").status_code == 400

    ok = create(
        [
            {
                "label": "Coerced",
                "match_criteria": {
                    "year": "1881",
                    "mint_mark": " S ",
                    "keywords_any": "Morgan",
                    "exclude_keywords": ["  Peace ", ""],
                    "bogus": "dropped",
                },
            }
        ]
    )
    assert ok.status_code == 201
    stored = UserAlbumSet.objects.get(pk=ok.json()["id"]).custom_slots_json[0]["match_criteria"]
    assert stored == {"year": 1881, "mint_mark": "S", "keywords_any": ["morgan"], "exclude_keywords": ["peace"]}


@pytest.mark.django_db
def test_album_patch_and_slot_errors(api_client, user_a):
    user, ws, token = user_a
    _plus(user)
    templ = UserAlbumSet.objects.create(workspace=ws, user=user, template=_tpl("morgan-dollars"), name="M")
    custom = _custom(user, ws, [{"position": 1, "label": "A", "match_criteria": {"year": 1}, "weight": 1}])

    assert _patch(api_client, f"/api/v1/registry/sets/{templ.id}", token, {"name": " "}).status_code == 400
    blocked = _patch(
        api_client, f"/api/v1/registry/sets/{templ.id}", token, {"custom_slots": [{"label": "x"}]}
    )
    assert blocked.status_code == 400
    assert _patch(api_client, f"/api/v1/registry/sets/{custom.id}", token, {"custom_slots": None}).status_code == 200
    assert _patch(api_client, f"/api/v1/registry/sets/{custom.id}", token, {"custom_slots": []}).status_code == 400

    no_slot = _put(api_client, f"/api/v1/registry/sets/{templ.id}/slots/99999", token, {"item_id": None})
    assert no_slot.status_code == 404

    other = _item(UserAlbumSet.objects.get(pk=templ.id).workspace, title="x", status=CollectionItem.Status.SOLD)
    sold = _put(api_client, f"/api/v1/registry/sets/{templ.id}/slots/1", token, {"item_id": str(other.id)})
    assert sold.status_code == 404

    # moving an item between slots removes its previous pin
    coin = _item(ws, title="Any coin", year="1878", denomination="Dollar")
    _put(api_client, f"/api/v1/registry/sets/{templ.id}/slots/1", token, {"item_id": str(coin.id)})
    _put(api_client, f"/api/v1/registry/sets/{templ.id}/slots/2", token, {"item_id": str(coin.id)})
    assert list(templ.assignments.values_list("position", flat=True)) == [2]


@pytest.mark.django_db
def test_flipper_coin_matches_coin_album_slots(user_a):
    from apps.registry.engine import item_family, slot_matches

    _, ws, _ = user_a
    ohio = _item(
        ws,
        title="2002-S Ohio State Quarter Proof",
        category=CollectionItem.Category.FLIPPER,
        year="2002",
        denomination="QUARTER DOLLAR",
    )
    assert item_family(ohio) == "COIN"
    assert (
        slot_matches(
            {
                "year": 2002,
                "denomination": "quarter",
                "keywords_any": ["ohio"],
                "category": "COIN",
            },
            ohio,
        )
        is not None
    )


@pytest.mark.django_db
def test_create_album_without_auto_match(api_client, user_a):
    user, ws, token = user_a
    _item(ws, title="1881-S Morgan Dollar", year="1881", mint_mark="S", denomination="Dollar")
    r = _post(api_client, "/api/v1/registry/sets/", token, {"template_id": str(_tpl("morgan-dollars").id), "auto_match": False})
    assert r.status_code == 201 and r.json()["summary"]["owned_slots"] == 0
    assert api_client.get(f"/api/v1/registry/templates/{_tpl('morgan-dollars').id}", **_h(token)).status_code == 200
    assert api_client.get("/api/v1/registry/templates/00000000-0000-0000-0000-000000000000", **_h(token)).status_code == 404


@pytest.mark.django_db
def test_wantlist_filters_and_patch_paths(api_client, user_a):
    user, ws, token = user_a
    a = _post(api_client, "/api/v1/wantlist/", token, {"title_query": "A coin", "grading_service": "NONE"}).json()
    _post(api_client, "/api/v1/wantlist/", token, {"title_query": "B coin", "grading_service": "NGC"})
    assert a["grading_service"] == ""
    assert len(api_client.get("/api/v1/wantlist/?grading_service=ngc", **_h(token)).json()) == 1

    # free user cannot flip alerts on through PATCH
    blocked = _patch(api_client, f"/api/v1/wantlist/{a['id']}", token, {"auto_alert": True, "max_price": "5"})
    assert blocked.status_code == 402
    # patching a non-target field keeps previous match info untouched
    WantListItem.objects.filter(pk=a["id"]).update(last_match_url="https://x")
    r = _patch(api_client, f"/api/v1/wantlist/{a['id']}", token, {"is_fulfilled": True, "notes": " n "})
    assert r.json()["last_match_url"] == "https://x" and r.json()["is_fulfilled"] is True
    cleared = _patch(api_client, f"/api/v1/wantlist/{a['id']}", token, {"max_price": "9"})
    assert cleared.json()["last_match_url"] == ""


@pytest.mark.django_db
def test_add_missing_slots_guard(api_client, user_a):
    user, ws, token = user_a
    album = UserAlbumSet.objects.create(workspace=ws, user=user, template=_tpl("morgan-dollars"), name="M")
    with patch("apps.registry.api.MAX_WANT_ITEMS_PER_BULK", 10):
        r = _post(api_client, "/api/v1/wantlist/add-missing-slots", token, {"album_id": str(album.id)})
    assert r.status_code == 400
    assert _post(api_client, "/api/v1/wantlist/add-missing-slots", token, {"album_id": "00000000-0000-0000-0000-000000000000"}).status_code == 404


@pytest.mark.django_db
def test_trade_list_raw_item_label(user_a):
    _, ws, _ = user_a
    _item(ws, title="Raw trader", status=CollectionItem.Status.FOR_SALE, market_value_unit=Decimal("12.50"))
    rows = wantlist.trade_list_rows(ws)
    assert rows[0]["grading_service"] == "Raw" and rows[0]["estimated_value"] == "12.50"
    assert "~$12.50" in wantlist.trade_list_text(ws)
    assert "Raw" in wantlist.trade_list_csv(ws)


# ----------------------------------------------------------- watcher edges


def _creds():
    return (
        patch("apps.registry.wantlist.resolve_workspace_secret", return_value="secret"),
        patch("apps.valuation.providers._get_ebay_token", return_value="tok"),
    )


@pytest.mark.django_db
@respx.mock
def test_watcher_edge_cases(user_a):
    user, ws, _ = user_a
    _plus(user)
    first = WantListItem.objects.create(
        workspace=ws, user=user, title_query="a", max_price=Decimal("100"), min_grade="xyz", auto_alert=True
    )
    WantListItem.objects.create(workspace=ws, user=user, title_query="b", max_price=Decimal("100"), auto_alert=True)
    respx.get("https://api.ebay.com/buy/browse/v1/item_summary/search").mock(
        return_value=httpx.Response(
            200,
            json={
                "itemSummaries": [
                    {"title": "bad price", "price": {"value": "n/a", "currency": "USD"}},
                    {"title": "zero", "price": {"value": "0", "currency": "USD"}},
                    {"title": "ok a", "price": {"value": "50", "currency": "USD"}, "itemWebUrl": "https://e/1"},
                    {"title": "ok b", "price": {"value": "60", "currency": "USD"}, "itemWebUrl": "https://e/2"},
                ]
            },
        )
    )
    c1, c2 = _creds()
    with c1, c2, patch("apps.registry.wantlist.send_email", return_value=True) as sent:
        stats = wantlist.check_want_list_targets()
    assert stats["checked"] == 2 and stats["alerted"] == 2 and sent.call_count == 2
    first.refresh_from_db()
    assert first.last_match_price == Decimal("50.00")


@pytest.mark.django_db
@respx.mock
def test_watcher_error_isolation_injected_client_and_no_email(user_a):
    user, ws, _ = user_a
    _plus(user)
    WantListItem.objects.create(workspace=ws, user=user, title_query="a", max_price=Decimal("100"), auto_alert=True)
    c1, c2 = _creds()
    with c1, c2, patch(
        "apps.registry.wantlist.find_listing_at_or_below_target", side_effect=RuntimeError("boom")
    ):
        with httpx.Client() as client:
            stats = wantlist.check_want_list_targets(client=client)
    assert stats["errors"] == 1 and stats["alerted"] == 0

    want = WantListItem.objects.get()
    type(want.user).objects.filter(pk=user.pk).update(email="")
    want.refresh_from_db()
    with patch("apps.registry.wantlist.send_email") as sent:
        wantlist._notify_match(want, {"title": "t", "price": Decimal("1"), "url": "u"})
    sent.assert_not_called()


def test_watcher_task_lock(settings):
    from django.core.cache import cache

    cache.add("lock:registry:check_want_list_targets", True, timeout=60)
    assert check_want_list_targets_task() == {"skipped": "locked"}
    cache.delete("lock:registry:check_want_list_targets")


@pytest.mark.django_db
def test_model_str_helpers(user_a):
    user, ws, _ = user_a
    t = _tpl("morgan-dollars")
    assert str(t) == "Morgan Dollars"
    assert "morgan-dollars#1" in str(t.slots.first())
    album = UserAlbumSet.objects.create(workspace=ws, user=user, template=t, name="Mine")
    assert str(album) == "Mine"
    assert str(WantListItem.objects.create(workspace=ws, user=user, title_query="q")) == "q"
    assert AlbumSlotAssignment.objects.count() == 0
