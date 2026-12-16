import uuid

from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):

    dependencies = [
        ("catalog", "0023_add_ux_polish_fields"),
    ]

    operations = [
        migrations.CreateModel(
            name="CollectionPack",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("set_key", models.SlugField(max_length=120, unique=True)),
                ("name", models.CharField(max_length=200)),
                (
                    "category",
                    models.CharField(
                        choices=[
                            ("COIN", "Coins"),
                            ("BULLION", "Bullion"),
                            ("PAPER", "Paper / Goldback"),
                            ("CARD", "Trading Cards"),
                            ("FRACK", "Frack / Fractional"),
                            ("SLAB", "Graded Slab Identity"),
                        ],
                        default="COIN",
                        max_length=16,
                    ),
                ),
                (
                    "coverage_tier",
                    models.CharField(
                        choices=[
                            ("CORE", "Core"),
                            ("EXTENDED", "Extended"),
                            ("CATALOG_LIMITED", "Catalog limited"),
                        ],
                        default="CORE",
                        max_length=24,
                    ),
                ),
                (
                    "provenance",
                    models.CharField(
                        choices=[
                            ("SEEDED", "Seeded"),
                            ("PROMOTED", "Promoted learning"),
                            ("OPERATOR", "Operator"),
                        ],
                        default="SEEDED",
                        max_length=16,
                    ),
                ),
                ("match_criteria_json", models.JSONField(blank=True, default=dict)),
                ("supports_condition_cues", models.BooleanField(default=False)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["name"]},
        ),
        migrations.CreateModel(
            name="CollectionPackSlot",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("position", models.PositiveIntegerField()),
                ("slot_key", models.SlugField(max_length=120)),
                ("label", models.CharField(max_length=200)),
                ("match_criteria_json", models.JSONField(blank=True, default=dict)),
                (
                    "pack",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="slots",
                        to="catalog.collectionpack",
                    ),
                ),
            ],
            options={"ordering": ["pack", "position"]},
        ),
        migrations.CreateModel(
            name="CollectionLearning",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                (
                    "kind",
                    models.CharField(
                        choices=[("SET", "Set checklist"), ("ITEM_TO_SET", "Item fingerprint → set")],
                        max_length=16,
                    ),
                ),
                ("cache_key", models.CharField(db_index=True, max_length=240, unique=True)),
                ("set_key", models.SlugField(blank=True, db_index=True, default="", max_length=120)),
                ("payload_json", models.JSONField(blank=True, default=dict)),
                ("confidence", models.FloatField(default=0.0)),
                ("hit_count", models.PositiveIntegerField(default=0)),
                ("distinct_vault_hits", models.PositiveIntegerField(default=0)),
                ("source_name", models.CharField(blank=True, default="BYOK_AI", max_length=80)),
                ("promoted_at", models.DateTimeField(blank=True, null=True)),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
            ],
            options={"ordering": ["-updated_at"]},
        ),
        migrations.AddConstraint(
            model_name="collectionpackslot",
            constraint=models.UniqueConstraint(
                fields=("pack", "position"), name="uniq_collection_pack_slot_pos"
            ),
        ),
        migrations.AddConstraint(
            model_name="collectionpackslot",
            constraint=models.UniqueConstraint(
                fields=("pack", "slot_key"), name="uniq_collection_pack_slot_key"
            ),
        ),
    ]
