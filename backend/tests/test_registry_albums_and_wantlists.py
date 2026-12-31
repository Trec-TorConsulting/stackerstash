"""Registry albums, cross-slab scoring, What-If simulator, Want-List/Trade-List and eBay watcher."""

from __future__ import annotations

from decimal import Decimal
from unittest.mock import patch

import httpx
import pytest
import respx
from django.core.management import call_command
from django.utils import timezone

from apps.accounts.models import AccountSubscription, PlanTier
from apps.catalog.models import CollectionItem
from apps.registry import engine
from apps.registry.models import (
    AlbumSlotAssignment,
    RegistrySlot,
    RegistryTemplate,
    UserAlbumSet,
    WantListItem,
)
from apps.registry.seeding import seed_registry_templates
from apps.registry.wantlist import check_want_list_targets


def _h(token, ws=None):
    h = {"HTTP_AUTHORIZATION": f"Bearer {token}"}
    if ws is not None:
        h["HTTP_X_WORKSPACE_ID"] = str(ws)
    return h


def _post(client, url, token, body=None, ws=None):
    return client.post(url, data=body or {}, content_type="application/json", **_h(token, ws))


def _patch(client, url, token, body):
    return client.patch(url, data=body, content_type="application/json", **_h(token))


def _put(client, url, token, body):
    return client.put(url, data=body, content_type="application/json", **_h(token))


def _upgrade(user, tier=PlanTier.PLUS):
    AccountSubscription.objects.update_or_create(
        user=user,
        defaults={
            "tier": tier,
            "source": AccountSubscription.Source.STRIPE,
            "status": AccountSubscription.Status.ACTIVE,
        },
    )


def _coin(ws, title, year, mint, service="NONE", grade="", **kw):
    return CollectionItem.objects.create(
        workspace=ws,
        category=kw.pop("category", CollectionItem.Category.COIN),
        title=title,
        year=str(year),
        mint_mark=mint,
        denomination=kw.pop("denomination", "Dollar"),
        grading_service=service,
        grade=grade,
        **kw,
    )


def _template(slug):
    seed_registry_templates()
    return RegistryTemplate.objects.get(slug=slug)


def _morgan_album(user, ws):
    return UserAlbumSet.objects.create(
        workspace=ws, user=user, template=_template("morgan-dollars"), name="Morgans"
    )


# ------------------------------------------------------------------ seeding


@pytest.mark.django_db
def test_seed_command_is_idempotent_and_creates_flagship_templates(capsys):
    from apps.registry.seed_data import TEMPLATES

    call_command("seed_registry_templates")
    first_slots = RegistrySlot.objects.count()
    expected_count = len(TEMPLATES)
    assert expected_count == 59
    assert RegistryTemplate.objects.count() == expected_count
    slugs = set(RegistryTemplate.objects.values_list("slug", flat=True))
    for required_slug in (
        "dansco-7070-us-type-set",
        "dansco-7070-gold-page",
        "morgan-dollars",
        "lincoln-cents",
        "lincoln-cents-whitman-1",
        "lincoln-cents-whitman-2",
        "indian-head-cents",
        "buffalo-nickels",
        "mercury-dimes",
        "standing-liberty-quarters",
        "walking-liberty-halves",
        "peace-dollars",
        "american-silver-eagles",
        "american-gold-eagles",
        "us-type-notes",
        "us-frn-12-districts",
        "goldbacks-complete-states",
        "canadian-1967-centennial",
        "pokemon-base-set",
        "mtg-power-nine",
    ):
        assert required_slug in slugs
    subcategories = set(RegistryTemplate.objects.values_list("subcategory", flat=True))
    assert subcategories == {
        "US_TYPE",
        "US_CENTS",
        "US_NICKELS",
        "US_DIMES",
        "US_QUARTERS",
        "US_HALVES",
        "US_DOLLARS",
        "BULLION",
        "CURRENCY",
        "WORLD",
        "CARDS",
    }
    assert RegistryTemplate.objects.get(slug="morgan-dollars").slots.count() == 96
    assert RegistryTemplate.objects.get(slug="pokemon-base-set").slots.count() == 102
    assert RegistryTemplate.objects.get(slug="american-silver-eagles").slots.count() == 42

    call_command("seed_registry_templates")
    assert RegistrySlot.objects.count() == first_slots
    assert RegistryTemplate.objects.count() == expected_count


@pytest.mark.django_db
def test_templates_api_auto_syncs_missing_and_returns_subcategory_and_key_counts(api_client, user_a):
    _, ws, tok = user_a
    # Seed a single stale template without subcategory to mimic an older prod DB.
    RegistryTemplate.objects.create(
        slug="dansco-7070-us-type-set",
        name="Old Dansco",
        category="COIN",
        subcategory="",
        is_official=True,
    )
    resp = api_client.get("/api/v1/registry/templates", **_h(tok, ws.id))
    assert resp.status_code == 200
    rows = resp.json()
    assert len(rows) == 59
    by_slug = {r["slug"]: r for r in rows}
    assert by_slug["morgan-dollars"]["subcategory"] == "US_DOLLARS"
    assert by_slug["morgan-dollars"]["key_date_count"] > 0
    assert by_slug["dansco-7070-us-type-set"]["slot_count"] == 76

    detail = api_client.get(
        f"/api/v1/registry/templates/{by_slug['dansco-7070-gold-page']['id']}",
        **_h(tok, ws.id),
    )
    assert detail.status_code == 200
    assert detail.json()["subcategory"] == "US_TYPE"
    assert detail.json()["key_date_count"] > 0


def test_denomination_key_supports_specialized_coins_gold_and_goldbacks():
    assert engine.denomination_key("Half Cent", "COIN") == "half_cent"
    assert engine.denomination_key("1/2 Cent", "COIN") == "half_cent"
    assert engine.denomination_key("Twenty Cent Piece", "COIN") == "twenty_cent"
    assert engine.denomination_key("20 Cent", "COIN") == "twenty_cent"
    assert engine.denomination_key("$20 Saint-Gaudens Double Eagle", "COIN") == "gold_20"
    assert engine.denomination_key("$10 Liberty Eagle", "COIN") == "gold_10"
    assert engine.denomination_key("$5 Indian Half Eagle", "COIN") == "gold_5"
    assert engine.denomination_key("$3 Indian Princess", "COIN") == "gold_3"
    assert engine.denomination_key("$2.50 Quarter Eagle", "COIN") == "gold_2_50"
    assert engine.denomination_key("1/2 Goldback", "PAPER") == "1/2_goldback"
    assert engine.denomination_key("25 Goldback", "PAPER") == "25_goldback"
    assert engine.denomination_key("100 Goldbacks", "PAPER") == "100_goldback"


@pytest.mark.django_db
def test_seed_updates_changed_slots_and_removes_stale_ones():
    seed_registry_templates()
    t = RegistryTemplate.objects.get(slug="us-type-notes")
    slot = t.slots.first()
    slot.label = "stale"
    slot.save()
    RegistrySlot.objects.create(template=t, position=999, label="extra", match_criteria_json={})
    stats = seed_registry_templates()
    assert stats["slots_updated"] == 1 and stats["slots_removed"] == 1
    t.refresh_from_db()
    assert not t.slots.filter(position=999).exists()
    assert t.slots.first().label != "stale"


# ------------------------------------------------------------------ scoring


def test_grade_parsing_is_unified_across_services():
    assert engine.parse_grade_points("MS65", "COIN") == 65
    assert engine.parse_grade_points("VF-30", "COIN") == 30
    assert engine.parse_grade_points("PSA 10", "CARD") == 70
    assert engine.parse_grade_points("9.5", "CARD") == 66.5
    assert engine.parse_grade_points("Very Fine", "COIN") == 30
    assert engine.parse_grade_points("", "COIN") is None


def test_bonuses_and_raw_label():
    slab = engine.score_inputs(grade="MS65 CAC EPQ", grading_service="PMG", family="PAPER")
    assert slab.bonus == 2.0 and slab.badges == ["CAC", "EPQ"]
    cacg = engine.score_inputs(grade="MS64", grading_service="CACG", family="COIN")
    assert cacg.bonus == 0.0 and not cacg.is_raw
    raw = engine.score_inputs(grade="MS65 CAC", grading_service="NONE", family="COIN")
    assert raw.is_raw and raw.bonus == 0.0 and raw.label == "Raw Est."


@pytest.mark.django_db
def test_mixed_pcgs_ngc_cacg_morgan_set_scores_all_slabs(user_a):
    user, ws, _ = user_a
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65")
    _coin(ws, "1893-S Morgan Dollar", 1893, "S", "NGC", "VF30")
    _coin(ws, "1885-CC Morgan Dollar", 1885, "CC", "CACG", "MS64")
    album = _morgan_album(user, ws)
    engine.auto_match_album(album)
    ev = engine.evaluate_album(album)
    owned = {r["label"]: r for r in ev["slots"] if r["status"] == "OWNED"}
    assert set(owned) == {"1881-S Morgan Dollar", "1893-S Morgan Dollar", "1885-CC Morgan Dollar"}
    assert ev["summary"]["grading_services"] == {"PCGS": 1, "NGC": 1, "CACG": 1}
    # 1893-S is a key date (weight 1.5): 30 * 1.5 = 45
    assert owned["1893-S Morgan Dollar"]["slot_score"] == 45.0
    assert ev["summary"]["total_score"] == 65.0 + 45.0 + 64.0 * 1.0
    weights = 1.0 + 1.5 + 1.0
    expected_avg = round((65 * 1.0 + 30 * 1.5 + 64 * 1.0) / weights, 2)
    assert ev["summary"]["average_grade"] == expected_avg
    assert ev["summary"]["owned_slots"] == 3 and ev["summary"]["total_slots"] == 96


@pytest.mark.django_db
def test_auto_match_respects_manual_assignments_and_prefers_best_grade(user_a):
    user, ws, _ = user_a
    low = _coin(ws, "1881-S Morgan Dollar", 1881, "S", "NGC", "MS62")
    high = _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS66")
    album = _morgan_album(user, ws)
    engine.auto_match_album(album)
    slot_1881s = next(s for s in album.slot_definitions() if s["label"] == "1881-S Morgan Dollar")
    assert album.assignments.get(position=slot_1881s["position"]).item_id == high.id

    AlbumSlotAssignment.objects.filter(album_set=album, position=slot_1881s["position"]).update(
        item=low, manual_override=True
    )
    stats = engine.auto_match_album(album)
    assert stats["kept_manual"] == 1
    assert album.assignments.get(position=slot_1881s["position"]).item_id == low.id


@pytest.mark.django_db
def test_matching_ignores_sold_wishlist_and_unrelated_items(user_a):
    user, ws, _ = user_a
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65", status=CollectionItem.Status.SOLD)
    _coin(ws, "1881-S Peace Dollar", 1881, "S", "PCGS", "MS65")
    _coin(ws, "1oz Silver Round", 2020, "", category=CollectionItem.Category.ROUND)
    album = _morgan_album(user, ws)
    engine.auto_match_album(album)
    assert album.assignments.count() == 0


@pytest.mark.django_db
def test_card_and_paper_matching(user_a):
    user, ws, _ = user_a
    CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.CARD,
        title="Charizard Base Set Holo",
        grading_service="PSA",
        grade="PSA 9",
        attributes={"card_game": "pokemon", "card_set": "Base Set", "card_number": "4/102"},
    )
    CollectionItem.objects.create(
        workspace=ws,
        category=CollectionItem.Category.PAPER,
        title="1935 $1 Silver Certificate",
        year="1935",
        denomination="$1",
        grading_service="PMG",
        grade="PMG 64 EPQ",
    )
    cards = UserAlbumSet.objects.create(
        workspace=ws, user=user, template=_template("pokemon-base-set"), name="Base"
    )
    notes = UserAlbumSet.objects.create(
        workspace=ws, user=user, template=_template("us-type-notes"), name="Notes"
    )
    engine.auto_match_album(cards)
    engine.auto_match_album(notes)
    ce = engine.evaluate_album(cards)
    owned = [r for r in ce["slots"] if r["status"] == "OWNED"]
    assert [r["label"] for r in owned] == ["#4 Charizard"]
    assert owned[0]["grade_points"] == 63.0  # PSA 9 x7
    ne = engine.evaluate_album(notes)
    note_row = next(r for r in ne["slots"] if r["status"] == "OWNED")
    assert note_row["label"].startswith("$1 Silver Certificate (1935)")
    assert note_row["bonus"] == 1.0


# ------------------------------------------------------------------ registry API


@pytest.mark.django_db
def test_templates_endpoint_lists_and_details(api_client, user_a):
    _, _, token = user_a
    resp = api_client.get("/api/v1/registry/templates", **_h(token))
    assert resp.status_code == 200
    data = resp.json()
    names = [t["name"] for t in data]
    assert names == sorted(names, key=str.lower)
    assert {t["slug"] for t in data} >= {"morgan-dollars", "lincoln-cents"}
    morgan = next(t for t in data if t["slug"] == "morgan-dollars")
    assert morgan["slot_count"] == 96
    detail = api_client.get(f"/api/v1/registry/templates/{morgan['id']}", **_h(token)).json()
    assert len(detail["slots"]) == 96 and detail["slots"][0]["position"] == 1


@pytest.mark.django_db
def test_album_crud_grid_and_auto_match(api_client, user_a):
    user, ws, token = user_a
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65")
    tid = str(_template("morgan-dollars").id)
    resp = _post(api_client, "/api/v1/registry/sets/", token, {"template_id": tid})
    assert resp.status_code == 201
    album = resp.json()
    assert album["name"] == "Morgan Dollars" and album["is_custom"] is False
    assert album["summary"]["owned_slots"] == 1
    owned = [s for s in album["slots"] if s["status"] == "OWNED"]
    assert owned[0]["item"]["grading_service"] == "PCGS" and owned[0]["item"]["is_slab"] is True

    listing = api_client.get("/api/v1/registry/sets/", **_h(token)).json()
    assert len(listing) == 1 and listing[0]["summary"]["completion_pct"] == round(1 / 96 * 100, 2)

    renamed = _patch(api_client, f"/api/v1/registry/sets/{album['id']}", token, {"name": "My Morgans"})
    assert renamed.json()["name"] == "My Morgans"

    _coin(ws, "1878 Morgan Dollar", 1878, "", "NGC", "MS63")
    rematched = _post(api_client, f"/api/v1/registry/sets/{album['id']}/auto-match", token)
    assert rematched.json()["summary"]["owned_slots"] == 2

    assert api_client.delete(f"/api/v1/registry/sets/{album['id']}", **_h(token)).status_code == 204
    assert api_client.get(f"/api/v1/registry/sets/{album['id']}", **_h(token)).status_code == 404


@pytest.mark.django_db
def test_template_suggestions_from_vault(api_client, user_a):
    _, ws, token = user_a
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65")
    _coin(ws, "1889 Morgan Dollar", 1889, "P", "PCGS", "MS63")
    resp = api_client.get("/api/v1/registry/templates/suggestions", **_h(token, ws.id))
    assert resp.status_code == 200
    suggestions = resp.json()
    morgan = next((s for s in suggestions if s["slug"] == "morgan-dollars"), None)
    assert morgan is not None
    assert morgan["matched_count"] == 2
    assert morgan["slot_count"] == 96

    # Starting the album removes it from suggestions
    created = _post(api_client, "/api/v1/registry/sets/", token, {"template_id": morgan["template_id"]})
    assert created.status_code == 201
    after = api_client.get("/api/v1/registry/templates/suggestions", **_h(token, ws.id)).json()
    assert not any(s["slug"] == "morgan-dollars" for s in after)


@pytest.mark.django_db
def test_custom_set_builder(api_client, user_a):
    user, ws, token = user_a
    _coin(ws, "2019 Silver Eagle", 2019, "", "NGC", "MS70", denomination="$1")
    body = {
        "name": "My Eagles",
        "custom_slots": [
            {"label": "2019 ASE", "match_criteria": {"year": 2019, "keywords_any": ["eagle"]}, "weight": 2},
            {"label": "2020 ASE", "match_criteria": {"year": 2020, "keywords_any": ["eagle"]}},
            {"label": "Anything silver"},
        ],
    }
    resp = _post(api_client, "/api/v1/registry/sets/", token, body)
    assert resp.status_code == 201
    out = resp.json()
    assert out["is_custom"] is True and out["summary"]["total_slots"] == 3
    assert out["summary"]["owned_slots"] == 1
    assert out["slots"][0]["slot_score"] == 140.0  # 70 * weight 2

    bad = _post(api_client, "/api/v1/registry/sets/", token, {"name": "x"})
    assert bad.status_code == 400
    both = _post(
        api_client,
        "/api/v1/registry/sets/",
        token,
        {"name": "x", "template_id": str(_template("morgan-dollars").id), "custom_slots": body["custom_slots"]},
    )
    assert both.status_code == 400

    patched = _patch(
        api_client,
        f"/api/v1/registry/sets/{out['id']}",
        token,
        {"custom_slots": [{"label": "Only 2019", "match_criteria": {"year": 2019, "keywords_any": ["eagle"]}}]},
    )
    assert patched.status_code == 200 and patched.json()["summary"]["total_slots"] == 1


@pytest.mark.django_db
def test_free_tier_one_album_quota_and_plus_unlimited(api_client, user_a):
    user, ws, token = user_a
    tid = str(_template("morgan-dollars").id)
    assert _post(api_client, "/api/v1/registry/sets/", token, {"template_id": tid}).status_code == 201
    blocked = _post(
        api_client, "/api/v1/registry/sets/", token, {"template_id": str(_template("lincoln-cents").id)}
    )
    assert blocked.status_code == 402
    body = blocked.json()
    assert body["code"] == "PLAN_LIMIT_REACHED" and body["limit_type"] == "registry_albums"
    assert body["limit"] == 1 and body["current_usage"] == 1

    _upgrade(user)
    ok = _post(api_client, "/api/v1/registry/sets/", token, {"template_id": str(_template("lincoln-cents").id)})
    assert ok.status_code == 201


@pytest.mark.django_db
def test_quota_not_enforced_when_billing_disabled(api_client, user_a, settings):
    settings.BILLING_ENFORCE_TIERS = False
    _, _, token = user_a
    for slug in ("morgan-dollars", "lincoln-cents"):
        r = _post(api_client, "/api/v1/registry/sets/", token, {"template_id": str(_template(slug).id)})
        assert r.status_code == 201


@pytest.mark.django_db
def test_manual_slot_assignment_clear_and_candidates(api_client, user_a):
    user, ws, token = user_a
    a = _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65")
    b = _coin(ws, "1881-S Morgan Dollar", 1881, "S", "NGC", "MS63")
    album = _morgan_album(user, ws)
    pos = next(s["position"] for s in album.slot_definitions() if s["label"] == "1881-S Morgan Dollar")

    cands = api_client.get(f"/api/v1/registry/sets/{album.id}/slots/{pos}/candidates", **_h(token)).json()
    assert [c["item"]["id"] for c in cands] == [str(a.id), str(b.id)]

    pinned = _put(api_client, f"/api/v1/registry/sets/{album.id}/slots/{pos}", token, {"item_id": str(b.id)})
    row = next(s for s in pinned.json()["slots"] if s["position"] == pos)
    assert row["item"]["id"] == str(b.id) and row["manual_override"] is True
    # auto-match does not displace the pin
    again = _post(api_client, f"/api/v1/registry/sets/{album.id}/auto-match", token)
    assert next(s for s in again.json()["slots"] if s["position"] == pos)["item"]["id"] == str(b.id)

    cleared = _put(api_client, f"/api/v1/registry/sets/{album.id}/slots/{pos}", token, {"item_id": None})
    assert next(s for s in cleared.json()["slots"] if s["position"] == pos)["status"] == "MISSING"
    reset = api_client.delete(f"/api/v1/registry/sets/{album.id}/slots/{pos}", **_h(token))
    assert next(s for s in reset.json()["slots"] if s["position"] == pos)["item"]["id"] == str(a.id)

    assert (
        api_client.get(f"/api/v1/registry/sets/{album.id}/slots/9999/candidates", **_h(token)).status_code == 404
    )


@pytest.mark.django_db
def test_albums_are_workspace_isolated_and_viewers_read_only(api_client, user_a, user_b, viewer_user):
    user, ws, token = user_a
    _, _, other_token = user_b
    _, _, viewer_token = viewer_user
    album = _morgan_album(user, ws)
    assert api_client.get(f"/api/v1/registry/sets/{album.id}", **_h(other_token)).status_code == 404
    assert api_client.delete(f"/api/v1/registry/sets/{album.id}", **_h(other_token)).status_code == 404

    v = _h(viewer_token, ws.id)
    assert api_client.get(f"/api/v1/registry/sets/{album.id}", **v).status_code == 200
    resp = api_client.delete(f"/api/v1/registry/sets/{album.id}", **v)
    assert resp.status_code == 403
    created = api_client.post(
        "/api/v1/registry/sets/",
        data={"template_id": str(album.template_id)},
        content_type="application/json",
        **v,
    )
    assert created.status_code == 403


@pytest.mark.django_db
def test_registry_requires_auth(api_client):
    assert api_client.get("/api/v1/registry/templates").status_code == 401
    assert api_client.get("/api/v1/wantlist/").status_code == 401


# ------------------------------------------------------------------ What If?


@pytest.mark.django_db
def test_what_if_upgrade_previews_without_persisting(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    owned = _coin(
        ws, "1895-O Morgan Dollar", 1895, "O", "PCGS", "MS63", market_value_unit=Decimal("900.00")
    )
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65")
    album = _morgan_album(user, ws)
    engine.auto_match_album(album)
    before = engine.evaluate_album(album)["summary"]
    assignments_before = list(album.assignments.values_list("position", "item_id", "manual_override"))
    item_before = CollectionItem.objects.get(pk=owned.pk).grade

    resp = _post(
        api_client,
        f"/api/v1/registry/sets/{album.id}/what-if",
        token,
        {
            "year": "1895",
            "mint_mark": "O",
            "title": "1895-O Morgan Dollar",
            "denomination": "Dollar",
            "grading_service": "PCGS",
            "grade": "MS65",
            "cost": "1800",
        },
    )
    assert resp.status_code == 200, resp.content
    out = resp.json()
    assert out["slot_label"] == "1895-O Morgan Dollar"
    assert out["is_upgrade"] is True and out["improves_set"] is True
    assert out["replaces_item_id"] == str(owned.id)
    assert out["grade_gain"] == 2.0
    assert out["score_delta"] == round(65 * 1.5 - 63 * 1.5, 2)
    assert out["projected"]["total_score"] == before["total_score"] + out["score_delta"]
    assert out["projected"]["owned_slots"] == before["owned_slots"]
    assert out["cost"] == "1800.00" and out["credit"] == "900.00" and out["net_cost_delta"] == "900.00"
    assert out["persisted"] is False

    # nothing was written
    assert engine.evaluate_album(album)["summary"] == before
    assert list(album.assignments.values_list("position", "item_id", "manual_override")) == assignments_before
    assert CollectionItem.objects.get(pk=owned.pk).grade == item_before
    assert CollectionItem.objects.count() == 2


@pytest.mark.django_db
def test_what_if_new_slot_and_no_credit_flag(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    album = _morgan_album(user, ws)
    resp = _post(
        api_client,
        f"/api/v1/registry/sets/{album.id}/what-if",
        token,
        {"slot_position": 1, "grading_service": "NGC", "grade": "MS64", "cost": "250.50", "cac": True},
    )
    out = resp.json()
    assert out["is_new_slot"] is True and out["is_upgrade"] is False
    assert out["completion_delta"] == round(1 / 96 * 100, 2)
    assert out["projected"]["owned_slots"] == 1
    assert out["net_cost_delta"] == "250.50"
    assert out["projected"]["total_score"] == 64 * 1.0 + 1.0  # CAC bonus applied
    assert album.assignments.count() == 0


@pytest.mark.django_db
def test_what_if_downgrade_is_not_an_improvement_and_bad_input(api_client, user_a):
    user, ws, token = user_a
    _upgrade(user)
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS66")
    album = _morgan_album(user, ws)
    engine.auto_match_album(album)
    out = _post(
        api_client,
        f"/api/v1/registry/sets/{album.id}/what-if",
        token,
        {"year": "1881", "mint_mark": "S", "title": "1881-S Morgan Dollar", "grading_service": "NGC", "grade": "MS60", "cost": "50"},
    ).json()
    assert out["improves_set"] is False and out["score_delta"] == 0 and out["credit"] == "0.00"

    unmatched = _post(
        api_client,
        f"/api/v1/registry/sets/{album.id}/what-if",
        token,
        {"year": "1700", "title": "mystery", "grade": "MS65"},
    )
    assert unmatched.status_code == 400
    neg = _post(
        api_client, f"/api/v1/registry/sets/{album.id}/what-if", token, {"slot_position": 1, "cost": "-5"}
    )
    assert neg.status_code == 400


@pytest.mark.django_db
def test_what_if_requires_plus(api_client, user_a):
    user, ws, token = user_a
    album = _morgan_album(user, ws)
    resp = _post(api_client, f"/api/v1/registry/sets/{album.id}/what-if", token, {"slot_position": 1, "grade": "MS65"})
    assert resp.status_code == 402
    assert resp.json()["limit_type"] == "registry_what_if"


# ------------------------------------------------------------------ Want-List


@pytest.mark.django_db
def test_wantlist_crud_and_validation(api_client, user_a):
    user, ws, token = user_a
    created = _post(
        api_client,
        "/api/v1/wantlist/",
        token,
        {"title_query": "1893-S Morgan Dollar", "max_price": "4500", "min_grade": "VF30", "grading_service": "pcgs"},
    )
    assert created.status_code == 201
    w = created.json()
    assert w["grading_service"] == "PCGS" and w["auto_alert"] is False

    assert api_client.get("/api/v1/wantlist/?q=morgan", **_h(token)).json()[0]["id"] == w["id"]
    assert api_client.get("/api/v1/wantlist/?alerts_only=true", **_h(token)).json() == []

    upd = _patch(api_client, f"/api/v1/wantlist/{w['id']}", token, {"max_price": "4000", "notes": "show"})
    assert upd.json()["max_price"] == "4000.00" and upd.json()["notes"] == "show"

    assert _post(api_client, "/api/v1/wantlist/", token, {"title_query": "  "}).status_code == 400
    assert _post(api_client, "/api/v1/wantlist/", token, {"title_query": "x", "max_price": "-1"}).status_code == 400
    assert (
        _post(api_client, "/api/v1/wantlist/", token, {"title_query": "x", "grading_service": "BOGUS"}).status_code
        == 400
    )

    assert api_client.delete(f"/api/v1/wantlist/{w['id']}", **_h(token)).status_code == 204
    assert api_client.get("/api/v1/wantlist/", **_h(token)).json() == []


@pytest.mark.django_db
def test_wantlist_alerts_gated_to_plus_and_need_target(api_client, user_a):
    user, ws, token = user_a
    body = {"title_query": "1893-S Morgan", "max_price": "4000", "auto_alert": True}
    blocked = _post(api_client, "/api/v1/wantlist/", token, body)
    assert blocked.status_code == 402 and blocked.json()["limit_type"] == "wantlist_alerts"
    _upgrade(user)
    assert _post(api_client, "/api/v1/wantlist/", token, {"title_query": "x", "auto_alert": True}).status_code == 400
    ok = _post(api_client, "/api/v1/wantlist/", token, body)
    assert ok.status_code == 201 and ok.json()["auto_alert"] is True
    no_target = _patch(api_client, f"/api/v1/wantlist/{ok.json()['id']}", token, {"max_price": None})
    assert no_target.status_code == 400


@pytest.mark.django_db
def test_add_missing_slots_bulk_action_is_idempotent_and_fulfills_on_match(api_client, user_a):
    user, ws, token = user_a
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65")
    album = _morgan_album(user, ws)
    engine.auto_match_album(album)

    r = _post(api_client, "/api/v1/wantlist/add-missing-slots", token, {"album_id": str(album.id)})
    assert r.status_code == 201
    assert r.json()["created"] == 95 and r.json()["skipped"] == 0
    assert WantListItem.objects.filter(source_album=album).count() == 95
    assert not WantListItem.objects.filter(title_query="1881-S Morgan Dollar").exists()

    again = _post(api_client, "/api/v1/wantlist/add-missing-slots", token, {"album_id": str(album.id)}).json()
    assert again["created"] == 0 and again["skipped"] == 95

    # acquiring a wanted coin and re-matching marks the want fulfilled and hides it by default
    want = WantListItem.objects.get(title_query="1878 Morgan Dollar")
    _coin(ws, "1878 Morgan Dollar", 1878, "", "NGC", "MS63")
    engine.auto_match_album(album)
    want.refresh_from_db()
    assert want.is_fulfilled is True
    listing = api_client.get("/api/v1/wantlist/", **_h(token)).json()
    assert all(w["id"] != str(want.id) for w in listing)
    assert any(
        w["id"] == str(want.id)
        for w in api_client.get("/api/v1/wantlist/?include_fulfilled=true", **_h(token)).json()
    )


@pytest.mark.django_db
def test_trade_list_and_export(api_client, user_a):
    user, ws, token = user_a
    _coin(ws, "1881-S Morgan Dollar", 1881, "S", "PCGS", "MS65", status=CollectionItem.Status.FOR_TRADE)
    _coin(ws, "=HYPERLINK(evil)", 1900, "O", status=CollectionItem.Status.FOR_SALE)
    _coin(ws, "Keeper", 1900, "O")
    rows = api_client.get("/api/v1/wantlist/trade-list", **_h(token)).json()
    assert {r["title"] for r in rows} == {"1881-S Morgan Dollar", "=HYPERLINK(evil)"}

    csv_out = api_client.get("/api/v1/wantlist/trade-list/export?format=csv", **_h(token)).json()
    assert csv_out["filename"] == "trade-list.csv" and "Keeper" not in csv_out["content"]
    assert "'=HYPERLINK(evil)" in csv_out["content"]
    assert "For Trade" in csv_out["content"]
    text_out = api_client.get("/api/v1/wantlist/trade-list/export?format=text", **_h(token)).json()
    assert "[TRADE] 1881-S Morgan Dollar" in text_out["content"]
    assert api_client.get("/api/v1/wantlist/trade-list/export?format=xml", **_h(token)).status_code == 400

    # items can be moved to FOR_TRADE through the existing item API
    keeper = CollectionItem.objects.get(title="Keeper")
    resp = _patch(api_client, f"/api/v1/catalog/items/{keeper.id}", token, {"status": "FOR_TRADE"})
    assert resp.status_code == 200 and resp.json()["status"] == "FOR_TRADE"


# ------------------------------------------------------------------ eBay watcher


def _mock_creds():
    return (
        patch("apps.registry.wantlist.resolve_workspace_secret", return_value="secret"),
        patch("apps.valuation.providers._get_ebay_token", return_value="tok"),
    )


def _ebay_payload():
    return {
        "itemSummaries": [
            {
                "title": "1893-S Morgan Dollar PCGS VF30",
                "price": {"value": "3900.00", "currency": "USD"},
                "itemWebUrl": "https://www.ebay.com/itm/1",
            },
            {
                "title": "1893-S Morgan Dollar PCGS VF25",
                "price": {"value": "3500.00", "currency": "USD"},
                "itemWebUrl": "https://www.ebay.com/itm/2",
            },
            {
                "title": "1893-S Morgan Dollar replica PCGS VF35",
                "price": {"value": "10.00", "currency": "USD"},
                "itemWebUrl": "https://www.ebay.com/itm/3",
            },
            {
                "title": "1893-S Morgan Dollar NGC VF30",
                "price": {"value": "3000.00", "currency": "USD"},
                "itemWebUrl": "https://www.ebay.com/itm/4",
            },
            {
                "title": "1893-S Morgan Dollar PCGS VF30 pricey",
                "price": {"value": "9000.00", "currency": "USD"},
                "itemWebUrl": "https://www.ebay.com/itm/5",
            },
        ]
    }


@pytest.mark.django_db
@respx.mock
def test_watcher_alerts_on_cheapest_matching_listing_and_dedupes(user_a):
    user, ws, _ = user_a
    _upgrade(user)
    want = WantListItem.objects.create(
        workspace=ws,
        user=user,
        title_query="1893-S Morgan Dollar",
        max_price=Decimal("4000"),
        min_grade="VF30",
        grading_service="PCGS",
        auto_alert=True,
    )
    route = respx.get("https://api.ebay.com/buy/browse/v1/item_summary/search").mock(
        return_value=httpx.Response(200, json=_ebay_payload())
    )
    p1, p2 = _mock_creds()
    with p1, p2, patch("apps.registry.wantlist.send_email", return_value=True) as sent:
        stats = check_want_list_targets()
        assert stats["checked"] == 1 and stats["alerted"] == 1
        want.refresh_from_db()
        # replica excluded, NGC filtered by service, VF25 below min grade, $9000 above target
        assert want.last_match_price == Decimal("3900.00")
        assert want.last_match_url.endswith("/itm/1")
        assert want.last_alert_at is not None and want.last_checked_at is not None
        assert sent.call_count == 1
        assert sent.call_args.kwargs["to"] == user.email
        assert "3900.00" in sent.call_args.kwargs["subject"]
        assert route.calls.last.request.url.params["filter"] == "price:[..4000.00],priceCurrency:USD"

        stats = check_want_list_targets(now=timezone.now())
        assert stats["alerted"] == 0 and sent.call_count == 1  # same listing within 24h


@pytest.mark.django_db
@respx.mock
def test_watcher_skips_free_users_missing_creds_and_fulfilled(user_a):
    user, ws, _ = user_a
    WantListItem.objects.create(
        workspace=ws, user=user, title_query="x", max_price=Decimal("10"), auto_alert=True
    )
    p1, p2 = _mock_creds()
    with p1, p2:
        stats = check_want_list_targets()
    assert stats["skipped"] == 1 and stats["checked"] == 0  # Free tier

    _upgrade(user)
    with patch("apps.registry.wantlist.resolve_workspace_secret", return_value=""):
        stats = check_want_list_targets()
    assert stats["skipped"] == 1 and stats["checked"] == 0  # no BYOK eBay credentials

    WantListItem.objects.update(is_fulfilled=True)
    p1, p2 = _mock_creds()
    with p1, p2:
        stats = check_want_list_targets()
    assert stats == {"checked": 0, "alerted": 0, "skipped": 0, "errors": 0}


@pytest.mark.django_db
@respx.mock
def test_watcher_handles_ebay_errors_and_task_wrapper(user_a):
    user, ws, _ = user_a
    _upgrade(user)
    WantListItem.objects.create(
        workspace=ws, user=user, title_query="x", max_price=Decimal("10"), auto_alert=True
    )
    respx.get("https://api.ebay.com/buy/browse/v1/item_summary/search").mock(return_value=httpx.Response(500))
    p1, p2 = _mock_creds()
    with p1, p2:
        from apps.registry.tasks import check_want_list_targets_task

        res = check_want_list_targets_task()
    assert res["checked"] == 1 and res["alerted"] == 0 and res["errors"] == 0


def test_beat_schedule_registers_watcher(settings):
    entry = settings.CELERY_BEAT_SCHEDULE["check-want-list-targets-every-6-hours"]
    assert entry["task"] == "apps.registry.tasks.check_want_list_targets_task"
