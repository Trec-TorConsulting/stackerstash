"""Regression & cutover tests for kb-fix-6-replace-pokemon-tcg-api."""

from __future__ import annotations

import json
from decimal import Decimal
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx
import pytest
from django.core.cache import cache

from apps.accounts.models import ProviderCredential
from apps.catalog.pokemon_crosswalk import (
    equivalent_pokemon_set_codes,
    normalize_pokemon_set_code,
    resolve_legacy_set_id,
    resolve_pokemon_card_id,
    resolve_tcgdex_set_id,
)
from apps.catalog.reference_models import StaticCardSpec
from apps.catalog.reference_sync import run_weekly_static_sync
from apps.valuation.providers import _select_tcgdex_price, lookup_tcgdex_card


class TestPokemonCrosswalk:
    def test_crosswalk_missing_file_and_blank_row(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from apps.catalog import pokemon_crosswalk

        pokemon_crosswalk._load_crosswalk.cache_clear()
        monkeypatch.setattr(pokemon_crosswalk, "_CROSSWALK_PATH", tmp_path / "missing.csv")
        assert pokemon_crosswalk.resolve_tcgdex_set_id("sv1") is None

        bad_csv = tmp_path / "crosswalk.csv"
        bad_csv.write_text("legacy_set_id,tcgdex_set_id,set_code,set_name,status\n,,X,Empty,MAPPED\nsv1,sv01,SVI,S&V,MAPPED\n", encoding="utf-8")
        pokemon_crosswalk._load_crosswalk.cache_clear()
        monkeypatch.setattr(pokemon_crosswalk, "_CROSSWALK_PATH", bad_csv)
        assert pokemon_crosswalk.resolve_tcgdex_set_id("sv1") == "sv01"
        pokemon_crosswalk._load_crosswalk.cache_clear()

    def test_legacy_to_tcgdex_and_back(self) -> None:
        assert resolve_tcgdex_set_id("sv1") == "sv01"
        assert resolve_tcgdex_set_id("sv01") == "sv01"
        assert resolve_tcgdex_set_id("SVI") == "sv01"
        assert resolve_tcgdex_set_id("sv3pt5") == "sv03.5"
        assert resolve_tcgdex_set_id("swsh12pt5") == "swsh12.5"
        assert resolve_tcgdex_set_id("base1") == "base1"
        assert resolve_tcgdex_set_id("") is None
        assert resolve_tcgdex_set_id("unknown_xyz") is None

        assert resolve_legacy_set_id("sv01") == "sv1"
        assert resolve_legacy_set_id("sv1") == "sv1"
        assert resolve_legacy_set_id("") is None
        assert resolve_legacy_set_id("unknown_xyz") is None

        assert normalize_pokemon_set_code("sv1") == "sv01"
        assert normalize_pokemon_set_code("unknown_set") == "unknown_set"
        assert normalize_pokemon_set_code("") == ""

        equiv = equivalent_pokemon_set_codes("sv1")
        assert "sv1" in equiv and "sv01" in equiv and "svi" in equiv
        assert equivalent_pokemon_set_codes("") == []

        assert resolve_pokemon_card_id("sv1-25") == "sv01-25"
        assert resolve_pokemon_card_id("sv3pt5-199") == "sv03.5-199"
        assert resolve_pokemon_card_id("badid") is None
        assert resolve_pokemon_card_id("unknown-1") is None


class TestTcgdexPricingAndLookup:
    def test_variant_aware_pricing_selection(self) -> None:
        prices = {
            "holofoil": {"lowPrice": 250.0, "marketPrice": 380.0, "highPrice": 600.0},
            "1st-edition-holofoil": {"lowPrice": 5000.0, "marketPrice": 8500.0, "highPrice": 12000.0},
        }
        # Ambiguous: multiple priced variants and no edition/finish cue
        assert _select_tcgdex_price(prices) == (None, None, None, None)

        # Exact: holo 1st Edition
        m, lo, hi, var = _select_tcgdex_price(prices, card_finish="Holo", card_edition="1st Edition")
        assert (m, lo, hi, var) == (Decimal("8500.00"), Decimal("5000.00"), Decimal("12000.00"), "1st-edition-holofoil")

        # Holo (non-1st)
        m2, _lo2, _hi2, var2 = _select_tcgdex_price(prices, card_finish="Holofoil")
        assert (m2, var2) == (Decimal("380.00"), "holofoil")

        # Single priced variant with no contradiction returns that variant
        single = {"normal": {"marketPrice": 1.25}}
        assert _select_tcgdex_price(single)[0] == Decimal("1.25")
        assert _select_tcgdex_price(single)[3] == "normal"

        # Reverse & empty
        rev = {"reverse-holofoil": {"marketPrice": 4.5}}
        assert _select_tcgdex_price(rev, card_finish="Reverse Holo")[0] == Decimal("4.50")
        assert _select_tcgdex_price({}) == (None, None, None, None)

    def test_lookup_tcgdex_card_legacy_id_and_caching(self) -> None:
        cache.clear()
        payload = {
            "id": "sv01-25",
            "localId": "25",
            "name": "Pikachu",
            "rarity": "Common",
            "illustrator": "Atsushi Furusawa",
            "set": {"id": "sv01", "name": "Scarlet & Violet", "cardCount": {"official": 198, "total": 258}},
            "pricing": {
                "tcgplayerId": 488001,
                "tcgplayer": {
                    "normal": {"lowPrice": 0.10, "marketPrice": 0.25, "highPrice": 1.00},
                    "reverse-holofoil": {"lowPrice": 0.20, "marketPrice": 0.75, "highPrice": 2.00},
                },
            },
        }
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = payload
        mock_resp.raise_for_status.return_value = None

        with patch("apps.valuation.providers.httpx.Client") as mock_client_cls:
            mock_client = mock_client_cls.return_value.__enter__.return_value
            mock_client.get.return_value = mock_resp

            res = lookup_tcgdex_card(
                "Pikachu",
                set_code="sv1",
                card_number="25",
                card_finish="Reverse Holo",
            )
            assert res is not None
            assert res["source"] == "TCGDEX"
            assert res["market_value"] == "0.75"
            assert res["catalog_numbers"]["tcgdex_id"] == "sv01-25"
            assert res["catalog_numbers"]["tcgplayer_id"] == "488001"
            assert "pokemontcg.io" not in mock_client.get.call_args.args[0]

            # Cached hit makes zero extra HTTP requests
            cached = lookup_tcgdex_card(
                "Pikachu",
                set_code="sv1",
                card_number="25",
                card_finish="Reverse Holo",
            )
            assert cached == res
            assert mock_client.get.call_count == 1

    def test_50_card_cutover_sample_matches_identity(self) -> None:
        pack_path = Path(__file__).resolve().parents[2] / "data" / "corpus" / "tcg_packs" / "pokemon.json"
        data = json.loads(pack_path.read_text(encoding="utf-8"))
        sample = data["cards"][:50]
        assert len(sample) >= 50
        for card in sample:
            set_code = card["set_code"]
            num = card["card_number"].split("/")[0]
            tcgdex_set = resolve_tcgdex_set_id(set_code)
            assert tcgdex_set is not None, f"Unmapped set code in pack: {set_code}"
            assert resolve_pokemon_card_id(f"{set_code}-{num}") == f"{tcgdex_set}-{num}"


@pytest.mark.django_db
class TestSyncAndRetiredCredentialApi:
    def test_weekly_sync_updates_legacy_in_place_and_flags_unmapped(self) -> None:
        legacy_set = StaticCardSpec.objects.create(
            ref_key="pokemon_set_sv1",
            card_game="Pokémon",
            set_name="Scarlet & Violet",
            set_code="SVI",
            card_number="SET_INDEX",
            card_name="Scarlet & Violet Set Index",
            source_name="POKEMON_TCG_PUBLIC",
            external_ids={"pokemon_tcg_set_id": "sv1"},
        )
        unmapped_set = StaticCardSpec.objects.create(
            ref_key="pokemon_set_zz_orphan",
            card_game="Pokémon",
            set_name="Orphan Promo",
            set_code="ZZO",
            card_number="SET_INDEX",
            card_name="Orphan Promo Set Index",
            source_name="POKEMON_TCG_PUBLIC",
            external_ids={"pokemon_tcg_set_id": "zz_orphan"},
        )

        def handler(request: httpx.Request) -> httpx.Response:
            assert "pokemontcg.io" not in str(request.url)
            if str(request.url) == "https://api.tcgdex.net/v2/en/sets":
                return httpx.Response(200, json=[{"id": "sv01", "name": "Scarlet & Violet", "releaseDate": "2023-03-31"}])
            if str(request.url) == "https://api.scryfall.com/sets":
                return httpx.Response(200, json={"data": []})
            if "ygoprodeck" in str(request.url):
                return httpx.Response(200, json=[])
            if "/sets/base" in str(request.url):
                return httpx.Response(200, json={"name": "Base Set", "cards": []})
            if "scryfall.com/cards/search" in str(request.url):
                return httpx.Response(200, json={"data": [], "has_more": False})
            return httpx.Response(200, json={})

        transport = httpx.MockTransport(handler)
        with httpx.Client(transport=transport) as http_client:
            run_weekly_static_sync(offline=False, client=http_client)

        legacy_set.refresh_from_db()
        unmapped_set.refresh_from_db()
        assert legacy_set.source_name == "TCGDEX_PUBLIC"
        assert legacy_set.external_ids.get("tcgdex_set_id") == "sv01"
        assert unmapped_set.extra_specs.get("needs_crosswalk_review") is True
        assert StaticCardSpec.objects.filter(ref_key="pokemon_set_sv01").count() == 0

    def test_retired_pokemon_tcg_key_rejected_by_api_and_not_in_choices(self, api_client, user_a) -> None:
        assert "POKEMON_TCG_API_KEY" not in dict(ProviderCredential.Provider.choices)
        _user, ws, token = user_a

        put_resp = api_client.put(
            "/api/v1/settings/credentials/POKEMON_TCG_API_KEY",
            data=json.dumps({"value": "secret-123"}),
            content_type="application/json",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_WORKSPACE_ID=str(ws.id),
        )
        assert put_resp.status_code == 400
        assert "retired" in put_resp.json()["detail"].lower()

        del_resp = api_client.delete(
            "/api/v1/settings/credentials/POKEMON_TCG_API_KEY",
            HTTP_AUTHORIZATION=f"Bearer {token}",
            HTTP_X_WORKSPACE_ID=str(ws.id),
        )
        assert del_resp.status_code == 400
        assert "retired" in del_resp.json()["detail"].lower()
