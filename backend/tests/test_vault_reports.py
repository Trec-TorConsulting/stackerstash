from decimal import Decimal

import pytest

from apps.catalog.models import CollectionItem
from apps.valuation.reports import COMPARISON_LABEL


@pytest.mark.django_db
def test_reports_rank_priced_weight_and_exclude_missing_weight(api_client, user_a, viewer_user):
    _, ws, owner_token = user_a
    _, _, viewer_token = viewer_user
    CollectionItem.objects.create(
        workspace=ws,
        title="Priced Silver Round",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("1"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("30.00"),
        market_value_unit=Decimal("40.00"),
        purchase_price=Decimal("20.00"),
    )
    CollectionItem.objects.create(
        workspace=ws,
        title="No Cost Silver Round",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("1"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("30.00"),
        market_value_unit=Decimal("35.00"),
        purchase_price=None,
    )
    CollectionItem.objects.create(
        workspace=ws,
        title="Unweighed Silver Round",
        category="ROUND",
        metal_type="SILVER",
        weight_value=Decimal("0"),
        weight_unit="OZ_T",
        purity=Decimal("0.999"),
        melt_value_unit=Decimal("40.00"),
        market_value_unit=Decimal("40.00"),
        purchase_price=Decimal("10.00"),
    )

    headers = {
        "HTTP_AUTHORIZATION": f"Bearer {viewer_token}",
        "HTTP_X_WORKSPACE_ID": str(ws.id),
    }
    resp = api_client.get("/api/v1/valuation/reports", **headers)
    assert resp.status_code == 200, resp.content
    body = resp.json()
    assert body["comparison_label"] == COMPARISON_LABEL
    titles = [row["title"] for row in body["sell_comparison"]]
    assert titles == ["Priced Silver Round"]
    assert "No Cost Silver Round" in [row["title"] for row in body["cost_basis_gaps"]]
    assert "Unweighed Silver Round" in [row["title"] for row in body["missing_weight"]]
    assert all(row["metal_type"] == "SILVER" for row in body["metal_allocation"])
    silver = body["metal_allocation"][0]
    assert Decimal(silver["fine_troy_oz"]) == Decimal("1.9980")
    assert "Unweighed" not in silver["melt_value"]
    assert Decimal(silver["melt_value"]) == Decimal("60.00")
    assert any(row["container"] == "Unassigned" for row in body["containers"])
    assert owner_token
