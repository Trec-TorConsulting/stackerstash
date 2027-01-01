from django.db import migrations

from apps.releases.seeding import seed_release_sources


def _seed_forward(apps, schema_editor):
    ReleaseSource = apps.get_model("releases", "ReleaseSource")
    seed_release_sources(source_model=ReleaseSource)


class Migration(migrations.Migration):
    dependencies = [
        ("releases", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(_seed_forward, migrations.RunPython.noop),
    ]
