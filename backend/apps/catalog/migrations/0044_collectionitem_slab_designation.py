from django.db import migrations, models


def _backfill_slab_designation(apps, schema_editor):
    CollectionItem = apps.get_model("catalog", "CollectionItem")
    for item in CollectionItem.objects.all().only("id", "attributes", "slab_designation"):
        attrs = item.attributes if isinstance(item.attributes, dict) else {}
        val = str(attrs.get("slab_designation") or "").strip()[:120]
        if val and not item.slab_designation:
            item.slab_designation = val
            item.save(update_fields=["slab_designation"])


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0043_collectionitem_slab_stickers"),
    ]

    operations = [
        migrations.AddField(
            model_name="collectionitem",
            name="slab_designation",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.RunPython(_backfill_slab_designation, migrations.RunPython.noop),
    ]
