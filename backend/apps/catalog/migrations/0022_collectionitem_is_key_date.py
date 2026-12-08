from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("catalog", "0021_variety_and_submissions"),
    ]

    operations = [
        migrations.AddField(
            model_name="collectionitem",
            name="is_key_date",
            field=models.BooleanField(default=False),
        ),
    ]
