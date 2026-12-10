"""Fine-weight range and incomplete melt totals."""

from decimal import Decimal
from io import StringIO
from types import SimpleNamespace

import pytest
from django.core.management import call_command

from apps.catalog.models import CollectionItem, backfill_fine_troy_ounces, compute_fine_troy_oz
from apps.catalog.silverback import (
    SILVERBACK_PURITY,
    apply_published_silverback_weight,
    normalize_silverback_candidate,
    parse_silverback_denomination,
)
from apps.valuation.models import SpotPriceSnapshot
from apps.valuation.services import compute_portfolio_summary, refresh_item_melt_from_latest_spot


@pytest.mark.django_db
def test_zero_fine_weight_silver_is_excluded_from_vault_melt(user_a):
    _, ws, _ = user_a
    weighed = CollectionItem.objects.create(
        workspace=ws,
        category="ROUND",
        title="1oz Silver Round",
        metal_type="SILVER",
        weight_value=Decimal("1"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("30.00"),
        market_value_unit=Decimal("35.00"),
    )
    missing = CollectionItem.objects.create(
        workspace=ws,
        category="ROUND",
        title="Unweighed Silver Round",
        metal_type="SILVER",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("40.00"),
        market_value_unit=Decimal("40.00"),
    )
    note = CollectionItem.objects.create(
        workspace=ws,
        category="PAPER",
        title="Series 1935 One Dollar Silver Certificate",
        metal_type="NONE",
        weight_value=Decimal("0"),
        purity=Decimal("0"),
        melt_value_unit=Decimal("0.00"),
        market_value_unit=Decimal("12.00"),
    )

    assert weighed.melt_weight_complete() is True
    assert missing.melt_weight_complete() is False
    assert missing.fine_troy_oz == Decimal("0.000000")
    assert note.melt_weight_complete() is True

    summary = compute_portfolio_summary(ws)
    assert summary["total_melt_value"] == weighed.vault_melt_value
    assert summary["total_melt_value"] != weighed.vault_melt_value + missing.total_melt_value
    assert summary["missing_metal_weight_count"] == 1
    silver = next(row for row in summary["metal_breakdown"] if row["metal_type"] == "SILVER")
    assert silver["fine_troy_oz"] == weighed.fine_troy_oz.quantize(Decimal("0.0001"))
    assert silver["melt_value"] == weighed.vault_melt_value


@pytest.mark.django_db
def test_fractional_and_kilogram_weights_produce_positive_melt(user_a):
    _, ws, _ = user_a
    SpotPriceSnapshot.objects.create(metal_type="SILVER", price_usd_per_troy_oz=Decimal("30.0000"))
    SpotPriceSnapshot.objects.create(metal_type="COPPER", price_usd_per_troy_oz=Decimal("4.5000"))

    grain = CollectionItem.objects.create(
        workspace=ws,
        category="ROUND",
        title="1/2000 oz Silver",
        metal_type="SILVER",
        weight_value=Decimal("0.000500"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
    )
    bar = CollectionItem.objects.create(
        workspace=ws,
        category="BAR",
        title="1kg Copper Bar",
        metal_type="COPPER",
        weight_value=Decimal("1"),
        weight_unit="KG",
        purity=Decimal("0.999"),
    )

    assert grain.fine_troy_oz == Decimal("0.000500")
    assert bar.fine_troy_oz == compute_fine_troy_oz(
        Decimal("1"), "KG", Decimal("0.999"), "COPPER"
    )
    refresh_item_melt_from_latest_spot(grain)
    refresh_item_melt_from_latest_spot(bar)
    grain.refresh_from_db()
    bar.refresh_from_db()
    assert grain.melt_value_unit > Decimal("0.00")
    assert bar.melt_value_unit > Decimal("0.00")
    assert grain.melt_value_unit == (grain.fine_troy_oz * Decimal("30")).quantize(Decimal("0.01"))


def test_silverback_uses_published_one_and_leaves_unknown_denomination_missing():
    known = normalize_silverback_candidate(
        {
            "title": "1 Hades Silverback",
            "category": "OTHER",
            "metal_type": "NONE",
            "weight_value": 0,
            "weight_unit": "OZ_T",
            "purity": 0,
        }
    )
    assert known["metal_type"] == "SILVER"
    assert known["weight_value"] == 0.001
    assert known["purity"] == 0.999

    unknown = normalize_silverback_candidate(
        {
            "title": "5 Silverback",
            "category": "PAPER",
            "metal_type": "NONE",
            "weight_value": 0,
            "weight_unit": "OZ_T",
            "purity": 0,
        }
    )
    assert unknown["weight_value"] == 0
    assert unknown["weight_value"] != 0.005


@pytest.mark.django_db
def test_backfill_uses_stored_weight_and_does_not_invent_from_title(user_a):
    _, ws, _ = user_a
    stored = CollectionItem.objects.create(
        workspace=ws,
        title="Generic Round",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("1"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
    )
    CollectionItem.objects.filter(pk=stored.pk).update(fine_troy_oz=Decimal("0"))
    titled = CollectionItem.objects.create(
        workspace=ws,
        title="1 oz Silver Eagle",
        category="COIN",
        metal_type="SILVER",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
    )
    gross = CollectionItem.objects.create(
        workspace=ws,
        title="Bar",
        category="BAR",
        metal_type="SILVER",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        gross_weight_grams=Decimal("31.1035"),
    )
    CollectionItem.objects.filter(pk=gross.pk).update(fine_troy_oz=Decimal("0"))

    backfill_fine_troy_ounces()
    stored.refresh_from_db()
    titled.refresh_from_db()
    gross.refresh_from_db()
    assert stored.fine_troy_oz == Decimal("0.999000")
    assert titled.fine_troy_oz == Decimal("0.000000")
    assert gross.fine_troy_oz > Decimal("0.9")


@pytest.mark.django_db
def test_backfill_fine_weights_management_command(user_a):
    _, ws, _ = user_a
    item = CollectionItem.objects.create(
        workspace=ws,
        title="1oz Silver Round",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("1"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
    )
    CollectionItem.objects.filter(pk=item.pk).update(fine_troy_oz=Decimal("0"))

    out = StringIO()
    call_command("backfill_fine_weights", stdout=out)
    item.refresh_from_db()
    assert item.fine_troy_oz == Decimal("0.999000")
    assert "Updated fine weight on 1 items." in out.getvalue()


def test_silverback_helpers_cover_edge_cases():
    assert parse_silverback_denomination("Gold Eagle") is None
    assert parse_silverback_denomination("Silverback mystery note") is None

    unchanged = {"title": "Gold Eagle", "weight_value": 1}
    assert normalize_silverback_candidate(unchanged) is unchanged

    bad_weight = normalize_silverback_candidate(
        {"title": "1 Hades Silverback", "weight_value": "not-a-number"}
    )
    assert bad_weight["weight_value"] == 0.001
    assert bad_weight["denomination"] == "1 Silverback"

    non_sb = SimpleNamespace(title="Morgan Dollar", series="", denomination="", notes="")
    assert apply_published_silverback_weight(non_sb) is False

    unknown_sb = SimpleNamespace(
        title="5 Silverback",
        series="",
        denomination="",
        notes="",
        metal_type="NONE",
        purity=Decimal("0"),
    )
    assert apply_published_silverback_weight(unknown_sb) is False
    assert unknown_sb.metal_type == "SILVER"
    assert unknown_sb.purity == SILVERBACK_PURITY

    already_weighed = SimpleNamespace(
        title="1 Hades Silverback",
        series="",
        denomination="",
        notes="",
        weight_value=Decimal("0.001"),
    )
    assert apply_published_silverback_weight(already_weighed) is False

    unweighed_sb = SimpleNamespace(
        title="1 Hades Silverback",
        series="",
        denomination="",
        notes="",
        category="OTHER",
        metal_type="NONE",
        weight_unit="G",
        purity=Decimal("0"),
        weight_value=Decimal("0"),
    )
    assert apply_published_silverback_weight(unweighed_sb) is True
    assert unweighed_sb.category == "PAPER"
    assert unweighed_sb.metal_type == "SILVER"
    assert unweighed_sb.weight_unit == "OZ_T"
    assert unweighed_sb.purity == SILVERBACK_PURITY
    assert unweighed_sb.weight_value == Decimal("0.001000")
    assert unweighed_sb.denomination == "1 Silverback"
