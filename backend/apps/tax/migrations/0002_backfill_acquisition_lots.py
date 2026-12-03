from django.db import migrations

from apps.tax.backfill import backfill_acquisition_lots


def forwards(apps, schema_editor):
    CollectionItem = apps.get_model("catalog", "CollectionItem")
    AcquisitionLot = apps.get_model("tax", "AcquisitionLot")
    backfill_acquisition_lots(CollectionItem, AcquisitionLot)


class Migration(migrations.Migration):
    dependencies = [
        ("tax", "0001_initial"),
    ]

    operations = [
        migrations.RunPython(forwards, migrations.RunPython.noop),
    ]
