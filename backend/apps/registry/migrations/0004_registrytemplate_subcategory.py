from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("registry", "0003_mintage_survival_transitions_and_slot_tier"),
    ]

    operations = [
        migrations.AddField(
            model_name="registrytemplate",
            name="subcategory",
            field=models.CharField(
                blank=True,
                choices=[
                    ("US_TYPE", "U.S. Type Sets"),
                    ("US_CENTS", "U.S. Cents & Copper"),
                    ("US_NICKELS", "U.S. Nickels"),
                    ("US_DIMES", "U.S. Dimes"),
                    ("US_QUARTERS", "U.S. Quarters"),
                    ("US_HALVES", "U.S. Half Dollars"),
                    ("US_DOLLARS", "U.S. Dollars"),
                    ("BULLION", "Sovereign Bullion"),
                    ("CURRENCY", "Paper Currency & Goldbacks"),
                    ("WORLD", "World Coins"),
                    ("CARDS", "Trading Cards"),
                ],
                default="",
                max_length=32,
            ),
        ),
    ]
