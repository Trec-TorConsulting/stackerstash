# Generated manually to move legacy FLIPPER items into top-level COIN category.

from django.db import migrations


def migrate_flipper_to_coin(apps, schema_editor):
    CollectionItem = apps.get_model("catalog", "CollectionItem")
    CollectionItem.objects.filter(category="FLIPPER").update(category="COIN")


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0044_collectionitem_slab_designation"),
    ]

    operations = [
        migrations.RunPython(migrate_flipper_to_coin, migrations.RunPython.noop),
    ]
