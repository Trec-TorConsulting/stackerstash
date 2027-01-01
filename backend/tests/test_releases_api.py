from datetime import date

import httpx
import pytest
import respx

from apps.releases.models import ReleaseSource, UpcomingRelease


@pytest.mark.django_db
def test_releases_api_requires_auth(api_client):
    assert api_client.get("/api/v1/releases").status_code == 401
    assert api_client.get("/api/v1/releases/producers").status_code == 401
    assert api_client.get("/api/v1/releases/highlights").status_code == 401
    assert api_client.post("/api/v1/releases/sync").status_code == 401


@pytest.mark.django_db
def test_releases_list_filtering_pagination_producers_and_highlights(api_client, user_a):
    _, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    src = ReleaseSource.objects.first()
    assert src is not None

    UpcomingRelease.objects.create(
        source=src,
        external_id="us-1",
        producer_slug="us-mint",
        producer_name="U.S. Mint",
        title="2027 American Gold Eagle Proof",
        summary="1 oz gold coin",
        category="gold",
        metal="gold",
        release_date=date(2027, 4, 15),
        release_date_label="2027-04-15",
        status=UpcomingRelease.Status.UPCOMING,
        source_url="https://www.usmint.gov/eagle-2027",
    )
    UpcomingRelease.objects.create(
        source=src,
        external_id="gb-1",
        producer_slug="goldback",
        producer_name="Goldback",
        title="2027 Florida Goldback Series",
        summary="New state currency note",
        category="currency",
        metal="gold",
        release_date=None,
        release_date_label="Q3 2027",
        status=UpcomingRelease.Status.ANNOUNCED,
        source_url="https://www.goldback.com/florida",
    )
    UpcomingRelease.objects.create(
        source=src,
        external_id="geiger-1",
        producer_slug="geiger",
        producer_name="Geiger Edelmetalle",
        title="2026 Noah's Ark 1 oz Silver",
        summary="Silver bullion coin",
        category="silver",
        metal="silver",
        release_date=date(2026, 11, 1),
        release_date_label="2026-11-01",
        status=UpcomingRelease.Status.RELEASED,
        source_url="https://www.geiger-edelmetalle.de/noah",
    )

    res_all = api_client.get("/api/v1/releases?page=1&page_size=2", **headers)
    assert res_all.status_code == 200
    body = res_all.json()
    assert body["total"] == 3
    assert body["total_pages"] == 2
    assert len(body["items"]) == 2
    # Soonest release_date first (2026-11-01), then 2027-04-15
    assert body["items"][0]["producer_slug"] != "goldback"
    assert str(src)
    assert str(UpcomingRelease.objects.first())

    res_filtered = api_client.get(
        "/api/v1/releases?producer=us-mint&status=upcoming&category=gold&search=Eagle",
        **headers,
    )
    assert res_filtered.status_code == 200
    assert res_filtered.json()["total"] == 1
    assert res_filtered.json()["items"][0]["title"] == "2027 American Gold Eagle Proof"

    res_producers = api_client.get("/api/v1/releases/producers", **headers)
    assert res_producers.status_code == 200
    producers = res_producers.json()
    assert len(producers) == 3
    assert producers[0]["producer_slug"] == "us-mint"
    assert producers[0]["upcoming_count"] == 1

    res_highlights = api_client.get("/api/v1/releases/highlights", **headers)
    assert res_highlights.status_code == 200
    highlights = res_highlights.json()
    assert len(highlights["upcoming"]) == 1
    assert len(highlights["announced"]) == 2


@pytest.mark.django_db
def test_releases_manual_sync_requires_admin_and_runs_for_staff(api_client, user_a):
    user, _, token = user_a
    headers = {"HTTP_AUTHORIZATION": f"Bearer {token}"}

    res_forbidden = api_client.post("/api/v1/releases/sync", **headers)
    assert res_forbidden.status_code == 403

    user.is_staff = True
    user.save(update_fields=["is_staff"])

    ReleaseSource.objects.filter(is_enabled=True).update(is_enabled=False)
    ReleaseSource.objects.create(
        slug="manual-test-src",
        name="Manual Test",
        producer_slug="us-mint",
        producer_name="U.S. Mint",
        adapter_key="rss_atom_feed",
        feed_url="https://example.com/manual.xml",
        website_url="https://example.com",
        is_enabled=True,
    )

    rss_xml = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>Manual Sync Coin</title>
      <link>https://example.com/manual-coin</link>
    </item></channel></rss>"""

    with respx.mock(assert_all_called=True) as router:
        router.get("https://example.com/manual.xml").mock(return_value=httpx.Response(200, text=rss_xml))
        res_ok = api_client.post("/api/v1/releases/sync?source_slug=manual-test-src", **headers)

    assert res_ok.status_code == 200
    assert res_ok.json()["triggered_by"] == "manual"
    assert res_ok.json()["sources_succeeded"] == 1
    assert res_ok.json()["items_created"] == 1
