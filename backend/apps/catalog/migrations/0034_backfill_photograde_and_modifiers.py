from __future__ import annotations

from django.db import migrations


def backfill_photograde_and_modifiers(apps, schema_editor):
    from apps.catalog.reference_data.grading import extract_grade_modifiers

    CollectionItem = apps.get_model("catalog", "CollectionItem")
    to_update = []
    qs = CollectionItem.objects.all().only(
        "id",
        "category",
        "grade",
        "estimated_grade",
        "photograde_user_grade",
        "attributes",
        "numeric_grade",
        "strike_designation",
        "color_designation",
        "is_details_grade",
        "details_reason",
        "surface_problems",
        "cac_sticker",
        "slab_generation",
    )
    for item in qs.iterator(chunk_size=500):
        attrs = item.attributes if isinstance(item.attributes, dict) else {}
        slab_desig = str(attrs.get("slab_designation") or "")
        primary_grade = str(item.grade or "").strip() or str(item.photograde_user_grade or "").strip() or str(item.estimated_grade or "").strip()
        if not primary_grade and not slab_desig:
            continue
        parsed = extract_grade_modifiers(primary_grade, slab_desig, category=item.category or "COIN")
        changed = False
        if item.numeric_grade is None and parsed["numeric_grade"] is not None:
            item.numeric_grade = parsed["numeric_grade"]
            changed = True
        if parsed["is_details_grade"] and not item.is_details_grade:
            item.is_details_grade = True
            changed = True
        if item.details_reason == "NONE" and parsed["details_reason"] != "NONE":
            item.details_reason = parsed["details_reason"]
            changed = True
        if not item.surface_problems and parsed["surface_problems"]:
            item.surface_problems = parsed["surface_problems"]
            changed = True
        if item.strike_designation == "NONE" and parsed["strike_designation"] != "NONE":
            item.strike_designation = parsed["strike_designation"]
            changed = True
        if item.color_designation == "NONE" and parsed["color_designation"] != "NONE":
            item.color_designation = parsed["color_designation"]
            changed = True
        if item.cac_sticker == "NONE" and parsed["cac_sticker"] != "NONE":
            item.cac_sticker = parsed["cac_sticker"]
            changed = True
        if not item.slab_generation and parsed["slab_generation"]:
            item.slab_generation = parsed["slab_generation"]
            changed = True
        if changed:
            to_update.append(item)
            if len(to_update) >= 500:
                CollectionItem.objects.bulk_update(
                    to_update,
                    [
                        "numeric_grade",
                        "is_details_grade",
                        "details_reason",
                        "surface_problems",
                        "strike_designation",
                        "color_designation",
                        "cac_sticker",
                        "slab_generation",
                    ],
                )
                to_update.clear()
    if to_update:
        CollectionItem.objects.bulk_update(
            to_update,
            [
                "numeric_grade",
                "is_details_grade",
                "details_reason",
                "surface_problems",
                "strike_designation",
                "color_designation",
                "cac_sticker",
                "slab_generation",
            ],
        )


def noop_reverse(apps, schema_editor):
    pass


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0033_collectionitem_photograde_and_modifiers"),
    ]

    operations = [
        migrations.RunPython(backfill_photograde_and_modifiers, noop_reverse),
    ]
