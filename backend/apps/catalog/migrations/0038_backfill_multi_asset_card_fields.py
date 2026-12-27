from __future__ import annotations

from django.db import migrations


def backfill_multi_asset_card_fields(apps, schema_editor):
    CollectionItem = apps.get_model("catalog", "CollectionItem")
    field_map = (
        ("card_game", "card_game", 64),
        ("set_name", "set_name", 160),
        ("set_code", "set_code", 32),
        ("card_number", "card_number", 32),
        ("rarity", "card_rarity", 64),
        ("card_finish", "card_finish", 64),
        ("card_edition", "card_edition", 64),
        ("language", "card_language", 32),
        ("raw_condition", "raw_condition", 16),
    )
    cols = [dest for _, dest, _ in field_map]
    to_update = []
    for item in CollectionItem.objects.all().only("id", "attributes", *cols).iterator(chunk_size=500):
        attrs = item.attributes if isinstance(item.attributes, dict) else {}
        if not attrs:
            continue
        changed = False
        for src_key, dest_col, max_len in field_map:
            if getattr(item, dest_col):
                continue
            raw_val = attrs.get(src_key)
            if raw_val not in (None, ""):
                setattr(item, dest_col, str(raw_val).strip()[:max_len])
                changed = True
        if changed:
            to_update.append(item)
            if len(to_update) >= 500:
                CollectionItem.objects.bulk_update(to_update, cols)
                to_update.clear()
    if to_update:
        CollectionItem.objects.bulk_update(to_update, cols)


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0037_multi_asset_indexed_fields"),
    ]

    operations = [
        migrations.RunPython(backfill_multi_asset_card_fields, noop_reverse),
    ]
