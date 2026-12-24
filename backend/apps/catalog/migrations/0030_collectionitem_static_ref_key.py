"""Add indexed CollectionItem.static_ref_key and backfill from catalog_numbers JSON."""

from __future__ import annotations

from django.db import migrations, models


def backfill_static_ref_key(apps, schema_editor) -> None:
    CollectionItem = apps.get_model("catalog", "CollectionItem")
    to_update = []
    for item in CollectionItem.objects.filter(static_ref_key="").iterator(chunk_size=200):
        cats = item.catalog_numbers if isinstance(item.catalog_numbers, dict) else {}
        ref_key = str(cats.get("static_ref_key") or "").strip()[:120]
        if ref_key:
            item.static_ref_key = ref_key
            to_update.append(item)
            if len(to_update) >= 200:
                CollectionItem.objects.bulk_update(to_update, ["static_ref_key"])
                to_update.clear()
    if to_update:
        CollectionItem.objects.bulk_update(to_update, ["static_ref_key"])


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0029_collectionitem_is_locked_itemphoto_cleaned_at_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="collectionitem",
            name="static_ref_key",
            field=models.CharField(blank=True, default="", max_length=120),
        ),
        migrations.AddIndex(
            model_name="collectionitem",
            index=models.Index(
                fields=["workspace", "static_ref_key"],
                name="cat_item_ws_static_ref_idx",
            ),
        ),
        migrations.RunPython(backfill_static_ref_key, migrations.RunPython.noop),
    ]
