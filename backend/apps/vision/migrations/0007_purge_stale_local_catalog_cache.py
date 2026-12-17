from __future__ import annotations

from django.db import migrations


def purge_stale_local_catalog_cache(apps, schema_editor) -> None:
    ImageIdentificationCache = apps.get_model("vision", "ImageIdentificationCache")
    stale_ids = []
    for row in ImageIdentificationCache.objects.filter(
        provider_used__in=["LOCAL_CATALOG", "COLLECTION_LEARNING"]
    ).iterator():
        cand = row.parsed_candidate or {}
        try:
            ver = int(cand.get("catalog_matcher_version") or 0)
        except (TypeError, ValueError):
            ver = 0
        if ver < 2:
            stale_ids.append(row.id)
    if stale_ids:
        ImageIdentificationCache.objects.filter(id__in=stale_ids).delete()


class Migration(migrations.Migration):

    dependencies = [
        ("vision", "0006_public_cert_identity"),
    ]

    operations = [
        migrations.RunPython(purge_stale_local_catalog_cache, migrations.RunPython.noop),
    ]
