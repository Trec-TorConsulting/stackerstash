from datetime import date

import httpx
import pytest
import respx
from celery.schedules import crontab
from django.conf import settings
from django.core.management import call_command

from apps.releases.models import ReleaseSource, ReleaseSyncRun, UpcomingRelease
from apps.releases.services import sync_releases
from apps.releases.tasks import sync_upcoming_releases_task


@pytest.mark.django_db
def test_sync_releases_isolates_errors_upserts_and_transitions_status():
    ReleaseSource.objects.all().delete()
    ok_src = ReleaseSource.objects.create(
        slug="ok-rss",
        name="OK RSS",
        producer_slug="us-mint",
        producer_name="U.S. Mint",
        adapter_key="rss_atom_feed",
        feed_url="https://example.com/ok.xml",
        website_url="https://example.com",
        default_category="coin",
    )
    bad_src = ReleaseSource.objects.create(
        slug="bad-rss",
        name="Bad RSS",
        producer_slug="geiger",
        producer_name="Geiger Edelmetalle",
        adapter_key="rss_atom_feed",
        feed_url="https://example.com/bad.xml",
        website_url="https://example.com",
        default_category="bullion",
    )

    past_release = UpcomingRelease.objects.create(
        source=ok_src,
        external_id="past-coin",
        producer_slug="us-mint",
        producer_name="U.S. Mint",
        title="Past Release",
        release_date=date(2026, 12, 1),
        status=UpcomingRelease.Status.UPCOMING,
        source_url="https://example.com/past",
    )

    rss_payload = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>2027 U.S. Mint Gold Eagle Proof</title>
      <link>https://example.com/eagle-2027</link>
      <guid>eagle-2027</guid>
      <description>Releasing April 10, 2027.</description>
    </item></channel></rss>"""

    with respx.mock(assert_all_called=True) as router:
        router.get("https://example.com/ok.xml").mock(return_value=httpx.Response(200, text=rss_payload))
        router.get("https://example.com/bad.xml").mock(return_value=httpx.Response(503, text="unavailable"))

        run = sync_releases(triggered_by="test", today=date(2027, 1, 1))

    assert run.sources_total == 2
    assert run.sources_succeeded == 1
    assert run.sources_failed == 1
    assert run.items_created == 1
    assert run.items_updated == 0

    past_release.refresh_from_db()
    assert past_release.status == UpcomingRelease.Status.RELEASED

    ok_src.refresh_from_db()
    assert ok_src.last_status == "success"
    assert ok_src.consecutive_failures == 0

    bad_src.refresh_from_db()
    assert bad_src.last_status == "error"
    assert bad_src.consecutive_failures == 1

    # Second run updates existing row without duplicating
    with respx.mock(assert_all_called=True) as router:
        router.get("https://example.com/ok.xml").mock(return_value=httpx.Response(200, text=rss_payload))
        run2 = sync_releases(triggered_by="manual", source_slug="ok-rss", today=date(2027, 1, 1))

    assert run2.sources_total == 1
    assert run2.items_created == 0
    assert run2.items_updated == 1
    assert UpcomingRelease.objects.filter(source=ok_src, external_id="eagle-2027").count() == 1


@pytest.mark.django_db
def test_sync_management_command_and_celery_task():
    ReleaseSource.objects.all().delete()
    ReleaseSource.objects.create(
        slug="cmd-rss",
        name="Cmd RSS",
        producer_slug="goldback",
        producer_name="Goldback",
        adapter_key="rss_atom_feed",
        feed_url="https://example.com/cmd.xml",
        website_url="https://example.com",
        default_category="currency",
    )

    rss_payload = """<?xml version="1.0" encoding="UTF-8"?>
    <rss version="2.0"><channel><item>
      <title>2027 Goldback New State Release</title>
      <link>https://example.com/gb-2027</link>
      <guid>gb-2027</guid>
      <description>New Goldback series announced.</description>
    </item></channel></rss>"""

    with respx.mock(assert_all_called=True) as router:
        router.get("https://example.com/cmd.xml").mock(return_value=httpx.Response(200, text=rss_payload))
        call_command("sync_upcoming_releases", source="cmd-rss")

    with respx.mock(assert_all_called=True) as router:
        router.get("https://example.com/cmd.xml").mock(return_value=httpx.Response(200, text=rss_payload))
        result = sync_upcoming_releases_task(triggered_by="schedule")

    assert result["sources_succeeded"] == 1
    assert result["items_updated"] == 1
    assert ReleaseSyncRun.objects.count() == 2
    assert str(ReleaseSyncRun.objects.first())


def test_celery_beat_schedule_registers_daily_release_sync():
    entry = settings.CELERY_BEAT_SCHEDULE["sync-upcoming-releases-daily"]
    assert entry["task"] == "apps.releases.tasks.sync_upcoming_releases_task"
    assert entry["schedule"] == crontab(minute=0, hour=5)


@pytest.mark.django_db
def test_seed_release_sources_command_is_idempotent():
    call_command("seed_release_sources")
    first_count = ReleaseSource.objects.count()
    assert first_count >= 10
    call_command("seed_release_sources")
    assert ReleaseSource.objects.count() == first_count
