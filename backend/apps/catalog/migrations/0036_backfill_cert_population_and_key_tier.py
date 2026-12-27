from __future__ import annotations

from django.db import migrations


def _parse_int(val):
    if val is None or isinstance(val, bool):
        return None
    text = str(val).strip()
    if text.isdigit():
        return int(text)
    return None


def backfill_cert_pop_and_key_tier(apps, schema_editor):
    CollectionItem = apps.get_model("catalog", "CollectionItem")
    to_update = []
    qs = CollectionItem.objects.all().only(
        "id",
        "attributes",
        "cert_population",
        "cert_population_higher",
        "is_key_date",
        "key_date_tier",
    )
    for item in qs.iterator(chunk_size=500):
        attrs = item.attributes if isinstance(item.attributes, dict) else {}
        changed = False
        if item.cert_population is None:
            pop = _parse_int(attrs.get("cert_population"))
            if pop is None:
                pop = _parse_int(attrs.get("population"))
            if pop is not None:
                item.cert_population = pop
                changed = True
        if item.cert_population_higher is None:
            pop_h = _parse_int(attrs.get("cert_population_higher"))
            if pop_h is None:
                pop_h = _parse_int(attrs.get("population_higher"))
            if pop_h is not None:
                item.cert_population_higher = pop_h
                changed = True
        if item.is_key_date and item.key_date_tier == "COMMON":
            item.key_date_tier = "KEY_DATE"
            changed = True
        if changed:
            to_update.append(item)
            if len(to_update) >= 500:
                CollectionItem.objects.bulk_update(
                    to_update,
                    ["cert_population", "cert_population_higher", "key_date_tier"],
                )
                to_update.clear()
    if to_update:
        CollectionItem.objects.bulk_update(
            to_update,
            ["cert_population", "cert_population_higher", "key_date_tier"],
        )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0035_mintage_survival_transitions_and_slot_tier"),
    ]

    operations = [
        migrations.RunPython(backfill_cert_pop_and_key_tier, noop_reverse),
    ]
