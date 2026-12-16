from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("accounts", "0023_platform_vision_usage"),
    ]

    operations = [
        migrations.AddField(
            model_name="workspace",
            name="collection_completeness_report_enabled",
            field=models.BooleanField(default=True),
        ),
        migrations.AddField(
            model_name="workspace",
            name="last_uplifted_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]
