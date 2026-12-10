import uuid

import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0015_workspace_buyback_spreads"),
        ("valuation", "0006_vault_valuation_snapshot_and_allocation_target"),
    ]

    operations = [
        migrations.CreateModel(
            name="AppraisalAiCache",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("cache_key", models.CharField(max_length=64)),
                ("valuation_mode", models.CharField(default="RETAIL", max_length=16)),
                ("payload", models.JSONField(blank=True, default=dict)),
                ("spot_map", models.JSONField(blank=True, default=dict)),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="appraisal_ai_caches",
                        to="accounts.workspace",
                    ),
                ),
            ],
        ),
        migrations.CreateModel(
            name="PhotoGradeCache",
            fields=[
                ("id", models.UUIDField(default=uuid.uuid4, editable=False, primary_key=True, serialize=False)),
                ("sha256", models.CharField(max_length=64)),
                ("estimated_grade", models.CharField(blank=True, default="", max_length=32)),
                ("estimated_grade_range", models.CharField(blank=True, default="", max_length=32)),
                ("estimated_grade_rationale", models.TextField(blank=True, default="")),
                ("raw_condition", models.CharField(blank=True, default="", max_length=8)),
                ("grading_upside_usd", models.CharField(blank=True, default="", max_length=32)),
                ("expires_at", models.DateTimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                (
                    "workspace",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="photo_grade_caches",
                        to="accounts.workspace",
                    ),
                ),
            ],
        ),
        migrations.AddConstraint(
            model_name="appraisalaicache",
            constraint=models.UniqueConstraint(
                fields=("workspace", "cache_key", "valuation_mode"),
                name="uniq_appraisal_ai_cache_ws_key_mode",
            ),
        ),
        migrations.AddConstraint(
            model_name="photogradecache",
            constraint=models.UniqueConstraint(
                fields=("workspace", "sha256"),
                name="uniq_photo_grade_cache_ws_sha",
            ),
        ),
    ]
