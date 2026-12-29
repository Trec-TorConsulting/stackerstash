"""Remove retired POKEMON_TCG_API_KEY credentials and provider choice."""

from django.db import migrations, models


def delete_retired_pokemon_tcg_keys(apps, schema_editor) -> None:
    ProviderCredential = apps.get_model("accounts", "ProviderCredential")
    ProviderCredential.objects.filter(provider="POKEMON_TCG_API_KEY").delete()


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0028_user_experience_mode"),
    ]

    operations = [
        migrations.RunPython(
            delete_retired_pokemon_tcg_keys,
            reverse_code=migrations.RunPython.noop,
        ),
        migrations.AlterField(
            model_name="providercredential",
            name="provider",
            field=models.CharField(
                choices=[
                    ("GEMINI", "Google Gemini API"),
                    ("OPENAI_API_KEY", "OpenAI API Key"),
                    ("ANTHROPIC_API_KEY", "Anthropic Claude API Key"),
                    ("GROQ_API_KEY", "Groq API Key (Free Tier)"),
                    ("OPENROUTER_API_KEY", "OpenRouter API Key (Free Models)"),
                    ("PCGS", "PCGS API Token"),
                    ("NGC", "NGC API Token"),
                    ("GREYSHEET_KEY", "Greysheet API Key"),
                    ("GREYSHEET_TOKEN", "Greysheet API Token"),
                    ("NUMISTA_KEY", "Numista API Key"),
                    ("NUMISMEDIA_KEY", "NumisMedia FMV API Key"),
                    ("EBAY_CLIENT_ID", "eBay App Client ID"),
                    ("EBAY_CLIENT_SECRET", "eBay App Client Secret"),
                    ("PRICECHARTING_API_KEY", "PriceCharting API Key"),
                    ("PSA_API_TOKEN", "PSA Cert API Token"),
                    ("TCGPLAYER_CLIENT_ID", "TCGplayer API Client ID"),
                    ("TCGPLAYER_CLIENT_SECRET", "TCGplayer API Client Secret"),
                    ("COLLECTR_API_KEY", "Collectr API Key"),
                    ("OLLAMA_URL", "Self-Hosted Ollama URL"),
                    ("OLLAMA_MODEL", "Self-Hosted Ollama Vision Model"),
                ],
                max_length=32,
            ),
        ),
    ]
